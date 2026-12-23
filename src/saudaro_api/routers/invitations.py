"""Accepting an invitation. The link in the email proves the address, so a new person needs no verify email."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from saudaro_api import audit, ratelimit
from saudaro_api.accounts import check_new_password, hit_or_refuse, upstream_error, write_audit
from saudaro_api.auth.provider import AuthUnavailable, EmailAlreadyExists
from saudaro_api.deps import DbSession, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.models import Company, CompanyMember, Invitation, Profile
from saudaro_api.schemas import AcceptedOut, AcceptInvitationIn, InvitationPreviewOut
from saudaro_api.security import sha256_hex

router = APIRouter(prefix="/v1/invitations", tags=["invitations"])


def _gone() -> AppError:
    return AppError("INVITE_EXPIRED", "This invitation has expired, was used or was cancelled.", 410)


def _missing(field: str, message: str) -> dict[str, str]:
    return {"field": field, "message": message}


@router.get("/preview", response_model=InvitationPreviewOut)
async def preview(
    request: Request, session: DbSession, token: Annotated[str, Query(min_length=16, max_length=256)]
) -> InvitationPreviewOut:
    await hit_or_refuse(session, ratelimit.INVITE_PREVIEW_PER_IP, client_ip(request) or "unknown")
    row = (
        await session.execute(
            select(Invitation.email, Invitation.role, Company.legal_name)
            .select_from(Invitation)
            .join(Company, Company.id == Invitation.company_id)
            .where(
                Invitation.token_hash == sha256_hex(token),
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > func.now(),
            )
        )
    ).first()
    if row is None:
        raise _gone()
    exists = (await session.execute(select(Profile.id).where(Profile.email == row.email))).first() is not None
    return InvitationPreviewOut(company_name=row.legal_name, email=row.email, role=row.role, account_exists=exists)


@router.post("/accept", response_model=AcceptedOut)
async def accept(body: AcceptInvitationIn, request: Request, svc: Svc, session: DbSession) -> AcceptedOut:
    # Claiming the row first makes the token single use even if two requests arrive together.
    invite = (
        await session.execute(
            update(Invitation)
            .where(
                Invitation.token_hash == sha256_hex(body.token),
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > func.now(),
            )
            .values(accepted_at=func.now())
            .returning(Invitation.id, Invitation.company_id, Invitation.email, Invitation.role)
        )
    ).first()
    if invite is None:
        raise _gone()

    existing = (await session.execute(select(Profile.id).where(Profile.email == invite.email))).scalar()
    new_user_id: str | None = None
    if existing:
        user_id = str(existing)
        busy = (
            await session.execute(
                select(CompanyMember.user_id).where(CompanyMember.user_id == user_id, CompanyMember.status == "active")
            )
        ).first()
        if busy:
            raise AppError("CONFLICT", "This account already belongs to a company.", 409)
    else:
        problems = []
        if not body.full_name:
            problems.append(_missing("full_name", "Your name is required."))
        if not body.password:
            problems.append(_missing("password", "Choose a password."))
        if not body.accepted_terms:
            problems.append(_missing("accepted_terms", "You must accept the terms."))
        if problems or not body.password or not body.full_name:
            raise AppError("VALIDATION_FAILED", "Some fields are not valid.", 422, extra={"field_errors": problems})
        await check_new_password(svc.breaches, body.password)
        try:
            new_user_id = await svc.auth.create_user(invite.email, body.password, confirmed=True)
        except EmailAlreadyExists as exc:
            # An account exists at Supabase but has no profile here; it must sign in and ask for a new invite.
            raise AppError("CONFLICT", "This email already has an account. Sign in instead.", 409) from exc
        except AuthUnavailable as exc:
            raise upstream_error() from exc
        user_id = new_user_id

    try:
        if new_user_id:
            await session.execute(insert(Profile).values(id=new_user_id, full_name=body.full_name, email=invite.email))
        membership = pg_insert(CompanyMember).values(company_id=invite.company_id, user_id=user_id, role=invite.role)
        await session.execute(
            membership.on_conflict_do_update(
                index_elements=[CompanyMember.company_id, CompanyMember.user_id],
                set_={"status": "active", "role": membership.excluded.role},
            )
        )
        await write_audit(
            session,
            request,
            audit.INVITATION_ACCEPTED,
            actor=user_id,
            company_id=invite.company_id,
            metadata={"invitation": invite.id, "new_account": bool(new_user_id)},
        )
        await session.commit()
    except Exception:
        await session.rollback()
        if new_user_id:
            await svc.auth.delete_user(new_user_id)
        raise
    return AcceptedOut(joined=True, new_account=bool(new_user_id))

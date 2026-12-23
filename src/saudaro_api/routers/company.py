"""The company, its team and its invitations. The company id always comes from the caller's membership."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import func, insert, select, update

from saudaro_api import audit, entitlements, ratelimit
from saudaro_api.accounts import hit_or_refuse, write_audit
from saudaro_api.deps import AnyMember, DbSession, OwnerOnly, OwnerOrAdmin, Svc
from saudaro_api.email import invitation_email, send_quietly
from saudaro_api.errors import AppError
from saudaro_api.mfa_core import StepUp, log_event
from saudaro_api.models import Company, CompanyMember, Invitation, Profile
from saudaro_api.schemas import (
    CompanyIn,
    CompanyOut,
    InvitationIn,
    InvitationOut,
    MemberOut,
    NumbersOut,
    RolePatch,
)
from saudaro_api.security import last4, mask, sha256_hex

router = APIRouter(prefix="/v1/company", tags=["company"])
INVITE_DAYS = 7


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def _context(company_id: str, field: str) -> str:
    return f"company:{company_id}:{field}"


async def _company(session: DbSession, company_id: str) -> CompanyOut:
    row = (
        await session.execute(
            select(
                Company.id,
                Company.legal_name,
                Company.kind,
                Company.country,
                Company.city,
                Company.address,
                Company.website,
                Company.registration_no_last4,
                Company.tax_no_last4,
                Company.status,
            ).where(Company.id == company_id)
        )
    ).first()
    if row is None:
        raise not_found()
    return CompanyOut(
        id=row.id,
        legal_name=row.legal_name,
        kind=row.kind,
        country=row.country,
        city=row.city,
        address=row.address,
        website=row.website,
        registration_no_masked=mask(row.registration_no_last4),
        tax_no_masked=mask(row.tax_no_last4),
        status=row.status,
    )


@router.get("", response_model=CompanyOut)
async def get_company(member: AnyMember, session: DbSession) -> CompanyOut:
    return await _company(session, member.company_id)


@router.put("", response_model=CompanyOut)
async def put_company(
    body: CompanyIn, request: Request, member: OwnerOrAdmin, svc: Svc, session: DbSession
) -> CompanyOut:
    values: dict[str, object] = {
        "legal_name": body.legal_name,
        "kind": body.kind,
        "country": body.country,
        "city": body.city,
        "address": body.address,
        "website": body.website,
        "updated_at": func.now(),
    }
    # A number that is left out keeps its stored value; a new one is encrypted before it is saved.
    if body.registration_no:
        values["registration_no_enc"] = svc.crypto.encrypt(
            body.registration_no, context=_context(member.company_id, "registration_no")
        )
        values["registration_no_last4"] = last4(body.registration_no)
    if body.tax_no:
        values["tax_no_enc"] = svc.crypto.encrypt(body.tax_no, context=_context(member.company_id, "tax_no"))
        values["tax_no_last4"] = last4(body.tax_no)
    await session.execute(update(Company).where(Company.id == member.company_id).values(**values))
    changed = sorted(k for k, v in body.model_dump().items() if v is not None)
    await write_audit(
        session,
        request,
        audit.COMPANY_UPDATED,
        actor=member.user_id,
        company_id=member.company_id,
        metadata={"fields": changed},  # field names only, never the values
    )
    return await _company(session, member.company_id)


@router.post("/reveal-numbers", response_model=NumbersOut)
async def reveal_numbers(
    request: Request, response: Response, member: OwnerOrAdmin, svc: Svc, session: DbSession
) -> NumbersOut:
    row = (
        await session.execute(
            select(Company.registration_no_enc, Company.tax_no_enc).where(Company.id == member.company_id)
        )
    ).first()
    if row is None:
        raise not_found()
    await write_audit(
        session, request, audit.COMPANY_NUMBERS_REVEALED, actor=member.user_id, company_id=member.company_id
    )
    response.headers["Cache-Control"] = "no-store"
    registration, tax = row.registration_no_enc, row.tax_no_enc
    return NumbersOut(
        registration_no=svc.crypto.decrypt(registration, context=_context(member.company_id, "registration_no"))
        if registration
        else None,
        tax_no=svc.crypto.decrypt(tax, context=_context(member.company_id, "tax_no")) if tax else None,
    )


# ---- team ----
@router.get("/members", response_model=list[MemberOut])
async def list_members(member: AnyMember, session: DbSession) -> list[MemberOut]:
    rows = (
        await session.execute(
            select(
                CompanyMember.user_id,
                Profile.full_name,
                Profile.email,
                CompanyMember.role,
                CompanyMember.created_at.label("joined_at"),
            )
            .join(Profile, Profile.id == CompanyMember.user_id)
            .where(CompanyMember.company_id == member.company_id, CompanyMember.status == "active")
            .order_by(CompanyMember.created_at)
        )
    ).all()
    return [
        MemberOut(
            user_id=r.user_id,
            full_name=r.full_name,
            email=r.email,
            role=r.role,
            joined_at=r.joined_at,
        )
        for r in rows
    ]


async def _lock_owners(session: DbSession, company_id: str) -> int:
    """Locks every owner row (always in the same order) and returns how many owners there are.

    Done first in each change, so two owners cannot demote or remove each other at the same moment.
    """
    rows = (
        await session.execute(
            select(CompanyMember.user_id)
            .where(
                CompanyMember.company_id == company_id, CompanyMember.role == "owner", CompanyMember.status == "active"
            )
            .order_by(CompanyMember.user_id)
            .with_for_update()
        )
    ).all()
    return len(rows)


async def _target(session: DbSession, company_id: str, user_id: str) -> str:
    """The target's current role, locked for the rest of the transaction. Another company's member is just not found."""
    role = (
        await session.execute(
            select(CompanyMember.role)
            .where(
                CompanyMember.company_id == company_id,
                CompanyMember.user_id == user_id,
                CompanyMember.status == "active",
            )
            .with_for_update()
        )
    ).scalar()
    if role is None:
        raise not_found()
    return str(role)


def _valid_uuid(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise not_found() from exc


@router.patch("/members/{user_id}", response_model=MemberOut)
async def change_role(
    user_id: str, body: RolePatch, request: Request, member: OwnerOnly, session: DbSession, _step_up: StepUp
) -> MemberOut:
    user_id = _valid_uuid(user_id)
    owners = await _lock_owners(session, member.company_id)
    old = await _target(session, member.company_id, user_id)
    if old == "owner" and body.role != "owner" and owners <= 1:
        raise AppError("CONFLICT", "A company must keep at least one owner.", 409)
    await session.execute(
        update(CompanyMember)
        .where(CompanyMember.company_id == member.company_id, CompanyMember.user_id == user_id)
        .values(role=body.role)
    )
    await write_audit(
        session,
        request,
        audit.MEMBER_ROLE_CHANGED,
        actor=member.user_id,
        company_id=member.company_id,
        metadata={"target": user_id, "from": old, "to": body.role},
    )
    members = await list_members(member, session)
    return next(m for m in members if m.user_id == user_id)


@router.delete("/members/{user_id}", status_code=204, response_class=Response)
async def remove_member(
    user_id: str, request: Request, member: OwnerOrAdmin, session: DbSession, _step_up: StepUp
) -> Response:
    user_id = _valid_uuid(user_id)
    owners = await _lock_owners(session, member.company_id)
    role = await _target(session, member.company_id, user_id)
    if role == "owner":
        if member.role != "owner":
            raise AppError("FORBIDDEN", "Only an owner can remove an owner.", 403)
        if owners <= 1:
            raise AppError("CONFLICT", "The last owner cannot be removed.", 409)
    await session.execute(
        update(CompanyMember)
        .where(CompanyMember.company_id == member.company_id, CompanyMember.user_id == user_id)
        .values(status="removed")
    )
    await write_audit(
        session,
        request,
        audit.MEMBER_REMOVED,
        actor=member.user_id,
        company_id=member.company_id,
        metadata={"target": user_id, "role": role},
    )
    return Response(status_code=204)


# ---- invitations ----
@router.post("/invitations", status_code=201, response_model=InvitationOut)
async def invite(
    body: InvitationIn, request: Request, member: OwnerOrAdmin, svc: Svc, session: DbSession, _step_up: StepUp
) -> InvitationOut:
    await hit_or_refuse(session, ratelimit.INVITES_PER_COMPANY, member.company_id)
    already = (
        await session.execute(
            select(CompanyMember.user_id)
            .join(Profile, Profile.id == CompanyMember.user_id)
            .where(
                CompanyMember.company_id == member.company_id,
                CompanyMember.status == "active",
                Profile.email == body.email,
            )
        )
    ).first()
    if already:
        raise AppError("CONFLICT", "This person is already on your team.", 409)
    await entitlements.check_seats(session, member.company_id)
    await session.execute(
        update(Invitation)
        .where(
            Invitation.company_id == member.company_id,
            Invitation.email == body.email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    token = secrets.token_urlsafe(32)
    row = (
        await session.execute(
            insert(Invitation)
            .values(
                company_id=member.company_id,
                email=body.email,
                role=body.role,
                token_hash=sha256_hex(token),
                invited_by=member.user_id,
                expires_at=datetime.now(UTC) + timedelta(days=INVITE_DAYS),
            )
            .returning(Invitation.id, Invitation.email, Invitation.role, Invitation.expires_at, Invitation.created_at)
        )
    ).one()
    names = (
        await session.execute(
            select(Profile.full_name.label("inviter"), Company.legal_name.label("company"))
            .select_from(Profile)
            .join(Company, Company.id == member.company_id)
            .where(Profile.id == member.user_id)
        )
    ).one()
    await write_audit(
        session,
        request,
        audit.INVITATION_SENT,
        actor=member.user_id,
        company_id=member.company_id,
        metadata={"invitation": row.id, "role": body.role},
    )
    await log_event(session, request, member.user_id, "team_member_invited", {"role": body.role})
    await session.commit()  # the invitation exists before the email goes out
    link = f"{str(svc.settings.app_base_url).rstrip('/')}/invitations/accept?token={token}"
    await send_quietly(
        svc.mailer,
        invitation_email(to=body.email, inviter=names.inviter, company=names.company, role=body.role, link=link),
    )
    return InvitationOut(
        id=row.id,
        email=row.email,
        role=row.role,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


@router.get("/invitations", response_model=list[InvitationOut])
async def list_invitations(member: OwnerOrAdmin, session: DbSession) -> list[InvitationOut]:
    rows = (
        await session.execute(
            select(Invitation.id, Invitation.email, Invitation.role, Invitation.expires_at, Invitation.created_at)
            .where(
                Invitation.company_id == member.company_id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > func.now(),
            )
            .order_by(Invitation.created_at.desc())
        )
    ).all()
    return [
        InvitationOut(
            id=r.id,
            email=r.email,
            role=r.role,
            expires_at=r.expires_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.delete("/invitations/{invitation_id}", status_code=204, response_class=Response)
async def cancel_invitation(invitation_id: str, request: Request, member: OwnerOrAdmin, session: DbSession) -> Response:
    invitation_id = _valid_uuid(invitation_id)
    result = await session.execute(
        update(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.company_id == member.company_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    if not result.rowcount:  # type: ignore[attr-defined]
        raise not_found()
    await write_audit(
        session,
        request,
        audit.INVITATION_CANCELLED,
        actor=member.user_id,
        company_id=member.company_id,
        metadata={"invitation": invitation_id},
    )
    return Response(status_code=204)

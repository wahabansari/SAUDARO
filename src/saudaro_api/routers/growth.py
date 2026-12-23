"""Referral programme and past-trade claims (docs/backend-module5.md sections 5.8, 5.10 and 6.4)."""

import contextlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from sqlalchemy import func, select

from saudaro_api import growth_core as gc
from saudaro_api import media, ratelimit
from saudaro_api import order_base as ob
from saudaro_api.access import StaffOnly, throttle_subject
from saudaro_api.accounts import write_audit
from saudaro_api.deps import AnyMember, DbSession, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m5 import HistoryClaim, HistoryFile, Referral, ReferralCode
from saudaro_api.notify import notify
from saudaro_api.rfq_core import not_found, uuid_or_404
from saudaro_api.schemas_m5 import ClaimAnswerIn, HistoryClaimIn, HistoryClaimStaffIn, InvitationsIn
from saudaro_api.security import sha256_hex
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

CLAIM_TOKEN_DAYS = 30
MAX_CLAIM_FILES = 5
MAX_OPEN_CLAIMS = 20


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/v1", tags=["growth"], dependencies=[Depends(no_store)])
staff = APIRouter(prefix="/v1/staff", tags=["staff"])


# ------------------------------------------------------------------ referral
def _link(svc: Svc, code: str) -> str:
    return f"{str(svc.settings.app_base_url).rstrip('/')}/signup?ref={code}"


@router.get("/referral")
async def my_referral(member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    code = await gc.code_of(session, member.company_id)
    return {"code": code, "link": _link(svc, code), **await gc.summary(session, member.company_id)}


@router.get("/referral/share-text")
async def share_text(member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    code = await gc.code_of(session, member.company_id)
    link = _link(svc, code)
    text = f"I trade on SAUDARO, a marketplace for verified import and export companies. Join with my link: {link}"
    return {
        "text": text, "whatsapp": f"https://wa.me/?text={quote(text)}",
        "linkedin": f"https://www.linkedin.com/sharing/share-offsite/?url={quote(link)}",
        "email": f"mailto:?subject={quote('Join me on SAUDARO')}&body={quote(text)}",
    }  # fmt: skip


def _inv_out(svc: Svc, row: Referral) -> dict[str, Any]:
    email = svc.crypto.decrypt(row.email_enc, context=f"invite:{row.company_id}") if row.email_enc else None
    return {
        "id": row.id, "channel": row.channel, "email": gc.mask_email(email) if email else None, "status": row.status,
        "counted": row.counted, "sent_at": row.sent_at, "joined_at": row.joined_at, "verified_at": row.verified_at,
        "reminders": row.reminder_count, "created_at": row.created_at,
    }  # fmt: skip


@router.post("/referral/invitations", status_code=202)
async def create_invitations(body: InvitationsIn, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, int]:
    ob.require_admin(member)
    await throttle_subject(svc, ratelimit.INVITE_EMAILS, f"{member.company_id}:calls")
    return await gc.invite(session, svc, member.company_id, member.user_id, [str(e) for e in body.emails])


@router.get("/referral/invitations")
async def list_invitations(
    member: AnyMember, session: DbSession, svc: Svc, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> dict[str, Any]:  # fmt: skip
    rows = (
        await session.execute(
            select(Referral)
            .where(Referral.company_id == member.company_id)
            .order_by(Referral.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    return {"items": [_inv_out(svc, r) for r in rows]}


async def _own_invitation(session: DbSession, member: Any, invitation_id: str) -> Referral:
    row = (
        await session.execute(
            select(Referral)
            .where(Referral.id == uuid_or_404(invitation_id), Referral.company_id == member.company_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    return row


@router.post("/referral/invitations/{invitation_id}/resend", status_code=202)
async def resend_invitation(invitation_id: str, member: AnyMember, session: DbSession) -> dict[str, bool]:
    ob.require_admin(member)
    row = await _own_invitation(session, member, invitation_id)
    return {"queued": await gc.remind(session, row)}


@router.delete("/referral/invitations/{invitation_id}", status_code=204)
async def cancel_invitation(invitation_id: str, member: AnyMember, session: DbSession) -> Response:
    ob.require_admin(member)
    row = await _own_invitation(session, member, invitation_id)
    if row.status == "invited":
        row.status = "cancelled"
        await session.flush()
    return Response(status_code=204)


@router.get("/public/referral/{code}")
async def public_code(code: str, request: Request, session: DbSession, svc: Svc) -> dict[str, Any]:
    await throttle_subject(svc, ratelimit.VERIFY_LOOKUP, client_ip(request) or "unknown")
    name = (
        await session.execute(
            select(Company.legal_name)
            .join(ReferralCode, ReferralCode.company_id == Company.id)
            .where(ReferralCode.code == code.strip().upper()[:16])
        )
    ).scalar_one_or_none()
    if name is None:
        raise not_found()
    return {"valid": True, "company_name": name}


@router.get("/public/email-optout/{token}")
async def optout_check(token: str, svc: Svc) -> dict[str, bool]:
    gc.read_optout(svc, token)
    return {"valid": True}


@router.post("/public/email-optout/{token}", status_code=204)
async def optout(token: str, session: DbSession, svc: Svc) -> Response:
    await gc.opt_out(session, gc.read_optout(svc, token))
    return Response(status_code=204)


# ------------------------------------------------------------------ past-trade claims
def _claim_out(svc: Svc, c: HistoryClaim, files: list[HistoryFile] | None = None) -> dict[str, Any]:
    email = (
        svc.crypto.decrypt(c.counterparty_email_enc, context=f"claim:{c.company_id}")
        if c.counterparty_email_enc
        else None
    )
    return {
        "id": c.id, "counterparty_name": c.counterparty_name, "counterparty_country": c.counterparty_country,
        "counterparty_email": gc.mask_email(email) if email else None, "goods_summary": c.goods_summary,
        "year": c.year, "status": c.status, "counterparty_answer": c.counterparty_answer,
        "reject_reason": c.reject_reason, "created_at": c.created_at,
        **({"files": [{"id": f.id, "kind": f.kind, "size": f.size} for f in files]} if files is not None else {}),
    }  # fmt: skip


@router.post("/history-claims", status_code=201)
async def create_claim(body: HistoryClaimIn, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    ob.require_admin(member)
    open_n = (
        await session.execute(
            select(func.count()).where(
                HistoryClaim.company_id == member.company_id, HistoryClaim.status.in_(("submitted", "in_review"))
            )
        )
    ).scalar_one()
    if open_n >= MAX_OPEN_CLAIMS:
        raise AppError("CONFLICT", "You have too many claims waiting for review.", 409)
    claim = HistoryClaim(
        company_id=member.company_id, counterparty_name=body.counterparty_name, counterparty_country=body.counterparty_country,
        goods_summary=body.goods_summary, year=body.year, created_by=member.user_id,
    )  # fmt: skip
    session.add(claim)
    await session.flush()
    if body.counterparty_email:
        claim.counterparty_email_enc = svc.crypto.encrypt(
            str(body.counterparty_email), context=f"claim:{member.company_id}"
        )
        token = secrets.token_urlsafe(16)
        claim.confirm_token_hash = sha256_hex(token)
        claim.confirm_expires_at = datetime.now(UTC) + timedelta(days=CLAIM_TOKEN_DAYS)
        session.add(Outbox(kind="claim.confirm", payload={"claim_id": claim.id, "token": token}))
    await session.flush()
    return _claim_out(svc, claim, [])


async def _own_claim(session: DbSession, member: Any, claim_id: str) -> HistoryClaim:
    claim = (
        await session.execute(
            select(HistoryClaim)
            .where(HistoryClaim.id == uuid_or_404(claim_id), HistoryClaim.company_id == member.company_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if claim is None:
        raise not_found()
    return claim


async def _files(session: DbSession, claim_id: str) -> list[HistoryFile]:
    return list(
        (
            await session.execute(
                select(HistoryFile).where(HistoryFile.claim_id == claim_id).order_by(HistoryFile.created_at)
            )
        ).scalars()
    )


@router.post("/history-claims/{claim_id}/files", status_code=201)
async def add_claim_file(
    claim_id: str, file: Annotated[UploadFile, File()], member: AnyMember, session: DbSession, svc: Svc,
    kind: Annotated[str, Query(pattern="^(invoice|bill_of_lading|other)$")] = "other",
) -> dict[str, Any]:  # fmt: skip
    ob.require_admin(member)
    claim = await _own_claim(session, member, claim_id)
    if claim.status not in ("submitted", "in_review"):
        raise AppError("CLAIM_BAD_STATE", "This claim is closed.", 409)
    if len(await _files(session, claim.id)) >= MAX_CLAIM_FILES:
        raise AppError("CONFLICT", "A claim can hold 5 files.", 409)
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, member.user_id)
    data = await media.read_limited(file, media.LIMIT_ORDER_DOC)
    mime = media.check_order_file(data)
    path = f"history/{member.company_id}/{claim.id}/{media.new_object_path(member.company_id, mime).rpartition('/')[2]}"
    try:
        await svc.storage.put(DEAL_BUCKET, path, data, mime)
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    row = HistoryFile(claim_id=claim.id, storage_path=path, sha256=media.sha256(data), size=len(data), kind=kind)
    session.add(row)
    await session.flush()
    return {"id": row.id, "kind": kind, "size": row.size}


@router.get("/history-claims")
async def list_claims(member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(HistoryClaim)
            .where(HistoryClaim.company_id == member.company_id)
            .order_by(HistoryClaim.created_at.desc())
            .limit(100)
        )
    ).scalars()
    return {"items": [_claim_out(svc, c) for c in rows]}


@router.get("/history-claims/{claim_id}")
async def get_claim(claim_id: str, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    claim = await _own_claim(session, member, claim_id)
    return _claim_out(svc, claim, await _files(session, claim.id))


@router.delete("/history-claims/{claim_id}", status_code=204)
async def delete_claim(claim_id: str, member: AnyMember, session: DbSession, svc: Svc) -> Response:
    ob.require_admin(member)
    claim = await _own_claim(session, member, claim_id)
    if claim.status != "submitted":
        raise AppError("CLAIM_BAD_STATE", "A claim under review cannot be deleted.", 409)
    paths = [f.storage_path for f in await _files(session, claim.id)]
    await session.delete(claim)
    await session.flush()
    if paths:
        with contextlib.suppress(StorageUnavailable):  # the orphan job removes them
            await svc.storage.delete(DEAL_BUCKET, paths)
    return Response(status_code=204)


async def _by_token(session: DbSession, token: str) -> HistoryClaim:
    claim = (
        await session.execute(
            select(HistoryClaim).where(HistoryClaim.confirm_token_hash == sha256_hex(token)).with_for_update()
        )
    ).scalar_one_or_none()
    if claim is None or (claim.confirm_expires_at and claim.confirm_expires_at < datetime.now(UTC)):
        raise not_found()
    return claim


@router.get("/public/history-claims/confirm/{token}")
async def confirm_page(token: str, request: Request, session: DbSession, svc: Svc) -> dict[str, Any]:
    await throttle_subject(svc, ratelimit.VERIFY_LOOKUP, client_ip(request) or "unknown")
    claim = await _by_token(session, token)
    company = (await session.execute(select(Company.legal_name).where(Company.id == claim.company_id))).scalar_one()
    return {"company_name": company, "goods_summary": claim.goods_summary, "year": claim.year}


@router.post("/public/history-claims/confirm/{token}", status_code=204)
async def confirm_answer(token: str, body: ClaimAnswerIn, request: Request, session: DbSession, svc: Svc) -> Response:
    await throttle_subject(svc, ratelimit.VERIFY_LOOKUP, client_ip(request) or "unknown")
    claim = await _by_token(session, token)
    claim.counterparty_answer, claim.confirm_token_hash = body.answer, None
    claim.status, claim.updated_at = "in_review", datetime.now(UTC)
    await session.flush()
    return Response(status_code=204)


# ------------------------------------------------------------------ staff
@staff.get("/history-claims")
async def staff_claims(
    who: StaffOnly, session: DbSession, svc: Svc, status: Annotated[str | None, Query(max_length=20)] = None
) -> dict[str, Any]:
    stmt = select(HistoryClaim, Company.legal_name).join(Company, Company.id == HistoryClaim.company_id)
    stmt = (
        stmt.where(HistoryClaim.status == status)
        if status
        else stmt.where(HistoryClaim.status.in_(("submitted", "in_review")))
    )
    rows = (await session.execute(stmt.order_by(HistoryClaim.created_at).limit(100))).all()
    return {
        "items": [
            {**_claim_out(svc, c, await _files(session, c.id)), "company_id": c.company_id, "company": name}
            for c, name in rows
        ]
    }


@staff.patch("/history-claims/{claim_id}")
async def staff_decide(
    claim_id: str, body: HistoryClaimStaffIn, request: Request, who: StaffOnly, session: DbSession, svc: Svc
) -> dict[str, Any]:
    claim = (
        await session.execute(select(HistoryClaim).where(HistoryClaim.id == uuid_or_404(claim_id)).with_for_update())
    ).scalar_one_or_none()
    if claim is None:
        raise not_found()
    if claim.status in ("confirmed", "rejected"):
        raise AppError("CLAIM_BAD_STATE", "This claim is already decided.", 409)
    if body.status == "rejected" and not body.reject_reason:
        raise AppError("VALIDATION_FAILED", "Some fields are invalid.", 422,
                       extra={"field_errors": [{"field": "reject_reason", "message": "Say why it was rejected."}]})  # fmt: skip
    claim.status, claim.reject_reason = body.status, body.reject_reason
    claim.reviewed_by, claim.reviewed_at, claim.updated_at = who.user_id, datetime.now(UTC), datetime.now(UTC)
    await session.flush()
    if body.status in ("confirmed", "rejected"):
        await notify(session, [claim.company_id], "claim.update", {})
    await write_audit(session, request, "staff.history_claim", actor=who.user_id, company_id=claim.company_id,
                      metadata={"claim_id": claim.id, "status": body.status})  # fmt: skip
    return _claim_out(svc, claim, await _files(session, claim.id))

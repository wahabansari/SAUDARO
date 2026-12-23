"""Reads and writes shared by several routers: the user summary, password rule and audit helpers."""

import hashlib
import hmac
from typing import Any

from fastapi import Request
from sqlalchemy import and_, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import audit, ratelimit
from saudaro_api.auth.provider import AuthSession
from saudaro_api.deps import client_ip, request_id
from saudaro_api.email import recovery_email, send_quietly, verification_email
from saudaro_api.errors import AppError
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_m2 import VerificationEvent
from saudaro_api.schemas import CompanySummary, SessionOut, UserSummary
from saudaro_api.security import BreachChecker
from saudaro_api.services import Services


async def user_summary(session: AsyncSession, user_id: str, email: str | None) -> UserSummary:
    row = (
        await session.execute(
            select(
                Profile.full_name,
                Profile.email,
                CompanyMember.role,
                Company.id.label("company_id"),
                Company.legal_name,
                Company.kind,
                Company.status,
            )
            .select_from(Profile)
            .outerjoin(CompanyMember, and_(CompanyMember.user_id == Profile.id, CompanyMember.status == "active"))
            .outerjoin(Company, Company.id == CompanyMember.company_id)
            .where(Profile.id == user_id)
        )
    ).first()
    if row is None:
        return UserSummary(id=user_id, email=email, full_name="", role=None, company=None)
    company = (
        CompanySummary(id=row.company_id, legal_name=row.legal_name, kind=row.kind, status=row.status)
        if row.company_id
        else None
    )
    return UserSummary(id=user_id, email=row.email or email, full_name=row.full_name, role=row.role, company=company)


async def session_out(session: AsyncSession, issued: AuthSession) -> SessionOut:
    return SessionOut(
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        expires_in=issued.expires_in,
        user=await user_summary(session, issued.user_id, issued.email),
    )


async def check_new_password(breaches: BreachChecker, password: str, field: str = "password") -> None:
    """Length is checked by the request schema; the breach list is checked here."""
    if await breaches.is_breached(password):
        raise AppError(
            "VALIDATION_FAILED",
            "Some fields are not valid.",
            422,
            extra={"field_errors": [{"field": field, "message": "This password appears in a known data breach."}]},
        )


async def write_audit(
    session: AsyncSession,
    request: Request,
    action: str,
    *,
    actor: str | None = None,
    company_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    await audit.write(
        session,
        action,
        actor_user_id=actor,
        company_id=company_id,
        ip=client_ip(request),
        request_id=request_id(request),
        metadata=metadata,
    )


def email_fingerprint(email: str, key: str) -> str:
    """A keyed hash (HMAC) so attempts can be linked in the audit log, but addresses cannot be guessed from it."""
    return hmac.new(key.encode(), email.lower().encode(), hashlib.sha256).hexdigest()[:16]


async def mail_link(svc: Services, session: AsyncSession, email: str, kind: str) -> None:
    """Make a one-time link for `email` and mail it. Unknown addresses get nothing, and the caller answers the same."""
    if kind == "email":
        known = (await session.execute(select(Profile.id).where(Profile.email == email))).first()
        if known is None:  # never ask Supabase for a link for a stranger
            return
    token = await svc.auth.issue_link(email, kind)
    if token is None:
        return
    base = str(svc.settings.app_base_url).rstrip("/")
    if kind == "email":
        message = verification_email(to=email, link=f"{base}/verify-email?token_hash={token}")
    else:
        message = recovery_email(to=email, link=f"{base}/reset-password?token_hash={token}")
    await send_quietly(svc.mailer, message)


def upstream_error() -> AppError:
    return AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 500)


async def hit_or_refuse(session: AsyncSession, limit: "ratelimit.Limit", subject: str) -> None:
    """Counts one try and saves the count at once, so it survives even if the request later fails."""
    wait = await ratelimit.hit(session, limit, subject)
    await session.commit()
    if wait is not None:
        raise ratelimit.rate_limited(wait)


async def grant_level_one(session: AsyncSession, user_id: str) -> None:
    """Level 1 ("Registered") is automatic once the email is confirmed and the company is recorded."""
    row = (
        await session.execute(
            select(Company.id, Company.verification_level)
            .join(CompanyMember, CompanyMember.company_id == Company.id)
            .where(CompanyMember.user_id == user_id, CompanyMember.status == "active")
        )
    ).first()
    if row is None or row.verification_level >= 1:
        return
    await session.execute(text("SELECT app.set_company_level(:c, 1, NULL)"), {"c": row.id})
    await session.execute(
        insert(VerificationEvent).values(
            company_id=row.id, level_from=0, level_to=1, reason="Email confirmed", actor_id=user_id
        )
    )

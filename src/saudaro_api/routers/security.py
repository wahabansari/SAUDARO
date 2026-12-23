"""Two-step verification and the Security tab: enrol an authenticator app, second step at sign-in, recovery codes,
turning it off, sessions, the activity list and the company's "require two-step for team" switch.

The sign-in service (Supabase) keeps the secret and checks the six digit code. This router owns everything around it.
"""

import secrets
from datetime import datetime
from typing import Annotated, Any

import segno
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, insert, select, update

from saudaro_api import ratelimit
from saudaro_api.accounts import hit_or_refuse, session_out, upstream_error
from saudaro_api.auth.provider import AuthUnavailable, EmailNotConfirmed, InvalidCode, InvalidCredentials
from saudaro_api.deps import DbSession, OwnerOnly, SignedIn, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.mfa_core import (
    RECOVERY_CODE_COUNT,
    StepUp,
    coarse_ip,
    company_settings,
    count_attempt,
    log_event,
    make_recovery_codes,
    notify,
    now,
    policy_for,
    record_attempt,
    recovery_codes_left,
    spend_recovery_code,
    touch_session,
    verified_factor,
    wrong_code,
)
from saudaro_api.models import CompanyMember
from saudaro_api.models_mfa import AuthSessionRow, CompanySettings, MfaFactor, MfaRecoveryCode, SecurityEvent

router = APIRouter(prefix="/v1", tags=["security"])

Code = Annotated[str, Field(pattern=r"^\d{6}$")]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CodeIn(_Body):
    code: Code


class EnrollmentCodeIn(_Body):
    factor_id: str = Field(min_length=8, max_length=80)
    code: Code


class DisableIn(_Body):
    password: str = Field(min_length=1, max_length=128)


class RecoveryLoginIn(_Body):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=8, max_length=24)


class TeamPolicyIn(_Body):
    require_team_mfa: bool


def _ts(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def _drop_factors(session: Any, svc: Any, user_id: str, *, only_pending: bool = False) -> None:
    query = select(MfaFactor).where(MfaFactor.user_id == user_id)
    if only_pending:
        query = query.where(MfaFactor.status == "pending")
    for factor in (await session.execute(query)).scalars().all():
        await svc.auth.delete_factor(user_id, factor.factor_id)
        await session.execute(delete(MfaFactor).where(MfaFactor.id == factor.id))


# ---------------------------------------------------------------- overview
@router.get("/security/overview")
async def overview(user: SignedIn, session: DbSession, svc: Svc) -> dict[str, Any]:
    factors = (
        (
            await session.execute(
                select(MfaFactor)
                .where(MfaFactor.user_id == user.id, MfaFactor.status == "verified")
                .order_by(MfaFactor.created_at)
            )
        )
        .scalars()
        .all()
    )
    policy = await policy_for(session, svc, user.id)
    changed = (
        await session.execute(
            select(func.max(SecurityEvent.created_at)).where(
                SecurityEvent.user_id == user.id, SecurityEvent.type == "password_changed"
            )
        )
    ).scalar_one()
    sessions = (
        await session.execute(select(func.count()).select_from(AuthSessionRow).where(AuthSessionRow.user_id == user.id))
    ).scalar_one()
    return {
        "mfa": {
            "enabled": bool(factors),
            "policy": policy.level,
            "grace_until": _ts(policy.grace_until),
            "second_factor_fresh": user.aal == "aal2",
            "factors": [
                {
                    "id": f.id,
                    "name": f.friendly_name,
                    "added_at": _ts(f.verified_at or f.created_at),
                    "last_used_at": _ts(f.last_used_at),
                }
                for f in factors
            ],
        },
        "recovery_codes": {"left": await recovery_codes_left(session, user.id), "total": RECOVERY_CODE_COUNT},
        "password_changed_at": _ts(changed),
        "sessions": int(sessions),
    }


# ---------------------------------------------------------------- set up
@router.post("/security/mfa/enroll")
async def enroll(user: SignedIn, session: DbSession, svc: Svc) -> dict[str, Any]:
    """Starts setup. The secret and the QR code are in this answer once and are never stored or logged here."""
    if await verified_factor(session, user.id) is not None:
        raise AppError("CONFLICT", "Two-step verification is already on.", 409)
    try:
        await _drop_factors(session, svc, user.id, only_pending=True)  # an abandoned earlier try
        enrolment = await svc.auth.enroll_totp(user.token, f"Authenticator app {secrets.token_hex(2)}")
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await session.execute(insert(MfaFactor).values(user_id=user.id, factor_id=enrolment.factor_id))
    qr = segno.make(enrolment.uri, error="m").svg_data_uri(scale=5, border=2, dark="#0B1B3A")
    return {"factor_id": enrolment.factor_id, "secret": enrolment.secret, "qr": qr}


@router.post("/security/mfa/verify-enrollment")
async def verify_enrollment(
    body: EnrollmentCodeIn, request: Request, user: SignedIn, session: DbSession, svc: Svc
) -> dict[str, Any]:
    """The factor is active only after a correct code. The first time, the answer also holds the recovery codes, once."""
    factor = (
        await session.execute(
            select(MfaFactor).where(
                MfaFactor.user_id == user.id, MfaFactor.factor_id == body.factor_id, MfaFactor.status == "pending"
            )
        )
    ).scalar_one_or_none()
    if factor is None:
        raise wrong_code()
    await count_attempt(session, request, user.id, "totp")
    try:
        issued = await svc.auth.verify_totp(user.token, factor.factor_id, body.code)
    except InvalidCode:
        await record_attempt(session, svc, request, user.id, user.email, "totp", success=False)
        raise wrong_code() from None
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await record_attempt(session, svc, request, user.id, user.email, "totp", success=True)
    await session.execute(
        update(MfaFactor)
        .where(MfaFactor.id == factor.id)
        .values(status="verified", verified_at=func.now(), last_used_at=func.now())
    )
    codes = await make_recovery_codes(session, user.id)
    await log_event(session, request, user.id, "mfa_enabled")
    await touch_session(session, request, user.id, issued.session_id)
    await notify(svc, request, user.email, "Two-step verification was turned on.")
    out = (await session_out(session, issued)).model_dump(mode="json")
    return {**out, "recovery_codes": codes}


# ---------------------------------------------------------------- second step and step-up
@router.post("/security/mfa/verify")
async def verify_second_step(
    body: CodeIn, request: Request, user: SignedIn, session: DbSession, svc: Svc
) -> dict[str, Any]:
    """The code after the password at sign-in, or a fresh check before a sensitive action. Returns an aal2 session."""
    factor = await verified_factor(session, user.id)
    if factor is None:
        raise wrong_code()
    await count_attempt(session, request, user.id, "totp")
    try:
        issued = await svc.auth.verify_totp(user.token, factor.factor_id, body.code)
    except InvalidCode:
        await record_attempt(session, svc, request, user.id, user.email, "totp", success=False)
        raise wrong_code() from None
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await record_attempt(session, svc, request, user.id, user.email, "totp", success=True)
    await session.execute(update(MfaFactor).where(MfaFactor.id == factor.id).values(last_used_at=func.now()))
    await touch_session(session, request, user.id, issued.session_id)
    return (await session_out(session, issued)).model_dump(mode="json")


# ---------------------------------------------------------------- recovery codes
@router.post("/security/recovery-codes")
async def regenerate_recovery_codes(request: Request, user: StepUp, session: DbSession, svc: Svc) -> dict[str, Any]:
    if await verified_factor(session, user.id) is None:
        raise AppError("CONFLICT", "Turn on two-step verification first.", 409)
    codes = await make_recovery_codes(session, user.id)
    await log_event(session, request, user.id, "recovery_codes_regenerated")
    await notify(svc, request, user.email, "Your recovery codes were replaced. The old ones no longer work.")
    return {"recovery_codes": codes}


@router.post("/auth/recovery")
async def sign_in_with_recovery_code(
    body: RecoveryLoginIn, request: Request, session: DbSession, svc: Svc
) -> dict[str, Any]:
    """Lost phone: password and one recovery code remove the lost factor and force a fresh setup. No aal2 is issued."""
    ip = client_ip(request) or "unknown"
    await hit_or_refuse(session, ratelimit.RECOVERY_FAILS_IP, ip)
    email = body.email.strip().lower()
    await hit_or_refuse(session, ratelimit.LOGIN_FAILS_PER_EMAIL, email)
    failure = AppError("MFA_RECOVERY_INVALID", "That did not work. Check your email, password and recovery code.", 400)
    try:
        issued = await svc.auth.login(email, body.password)
    except (InvalidCredentials, EmailNotConfirmed):
        raise failure from None
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await count_attempt(session, request, issued.user_id, "recovery")
    if not await spend_recovery_code(session, issued.user_id, body.code):
        await record_attempt(session, svc, request, issued.user_id, issued.email, "recovery", success=False)
        raise failure
    try:
        await _drop_factors(session, svc, issued.user_id)
    except AuthUnavailable as exc:
        await session.rollback()  # the code stays unused if the factor could not be removed
        raise upstream_error() from exc
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == issued.user_id))
    await record_attempt(session, svc, request, issued.user_id, issued.email, "recovery", success=True)
    await ratelimit.clear(session, ratelimit.LOGIN_FAILS_PER_EMAIL, email)
    await log_event(session, request, issued.user_id, "mfa_recovery_used")
    await touch_session(session, request, issued.user_id, issued.session_id)
    await notify(svc, request, issued.email, "A recovery code was used. Two-step verification was removed.")
    out = (await session_out(session, issued)).model_dump(mode="json")
    return {"must_reenroll": True, **out}


# ---------------------------------------------------------------- turn off
@router.post("/security/mfa/disable", status_code=200)
async def disable(body: DisableIn, request: Request, user: StepUp, session: DbSession, svc: Svc) -> dict[str, bool]:
    if (await policy_for(session, svc, user.id)).level == "required":
        raise AppError("mfa_cannot_disable", "Your role needs two-step verification, so it cannot be turned off.", 403)
    if not user.email:
        raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401)
    await hit_or_refuse(session, ratelimit.REAUTH_TRIES, user.id)
    try:
        check = await svc.auth.login(user.email, body.password)
    except (InvalidCredentials, EmailNotConfirmed):
        raise AppError("REAUTH_REQUIRED", "That password is not correct.", 403) from None
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await ratelimit.clear(session, ratelimit.REAUTH_TRIES, user.id)
    try:
        await svc.auth.logout(check.access_token, scope="local")  # the session made just to check the password
        await _drop_factors(session, svc, user.id)
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    await log_event(session, request, user.id, "mfa_disabled")
    await notify(svc, request, user.email, "Two-step verification was turned off.")
    return {"ok": True}


# ---------------------------------------------------------------- activity and sessions
@router.get("/security/events")
async def events(user: SignedIn, session: DbSession) -> dict[str, Any]:
    rows = (
        (
            await session.execute(
                select(SecurityEvent)
                .where(SecurityEvent.user_id == user.id)
                .order_by(SecurityEvent.created_at.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    from saudaro_api.mfa_core import device_of

    items = []
    for row in rows:
        device, browser = device_of(row.user_agent or "")
        items.append(
            {"id": row.id, "type": row.type, "created_at": _ts(row.created_at), "device": f"{device}, {browser}",
             "network": coarse_ip(str(row.ip)) if row.ip else None}
        )  # fmt: skip
    return {"items": items}


@router.get("/security/sessions")
async def sessions(user: SignedIn, session: DbSession) -> dict[str, Any]:
    rows = (
        (
            await session.execute(
                select(AuthSessionRow)
                .where(AuthSessionRow.user_id == user.id)
                .order_by(AuthSessionRow.last_seen_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "device": r.device,
                "browser": r.browser,
                "network": coarse_ip(str(r.ip)) if r.ip else None,
                "last_active": _ts(r.last_seen_at),
                "current": bool(user.session_id) and r.session_id == user.session_id,
            }
            for r in rows
        ]
    }


@router.post("/security/sessions/revoke-others", status_code=200)
async def revoke_others(request: Request, user: SignedIn, session: DbSession, svc: Svc) -> dict[str, bool]:
    try:
        await svc.auth.logout(user.token, scope="others")
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await session.execute(
        delete(AuthSessionRow).where(
            AuthSessionRow.user_id == user.id, AuthSessionRow.session_id != (user.session_id or "")
        )
    )
    await log_event(session, request, user.id, "session_revoked", {"scope": "others"})
    return {"ok": True}


# ---------------------------------------------------------------- company switch
async def _team_state(session: Any, svc: Any, company_id: str) -> dict[str, Any]:
    cfg = await company_settings(session, company_id)
    grace_end = (
        cfg.require_team_mfa_since.timestamp() + svc.settings.mfa_team_grace_days * 86400
        if cfg.require_team_mfa and cfg.require_team_mfa_since
        else None
    )
    rows = (
        await session.execute(
            select(CompanyMember.user_id, func.count(MfaFactor.id))
            .select_from(CompanyMember)
            .outerjoin(MfaFactor, (MfaFactor.user_id == CompanyMember.user_id) & (MfaFactor.status == "verified"))
            .where(CompanyMember.company_id == company_id, CompanyMember.status == "active")
            .group_by(CompanyMember.user_id)
        )
    ).all()
    now_ts = now().timestamp()

    def label(has: int) -> str:
        if has:
            return "on"
        return "grace" if cfg.require_team_mfa and grace_end and now_ts < grace_end else "off"

    return {
        "require_team_mfa": cfg.require_team_mfa,
        "grace_until": datetime.fromtimestamp(grace_end).astimezone().isoformat() if grace_end else None,
        "members": [{"user_id": r[0], "mfa": label(r[1])} for r in rows],
    }


@router.get("/company/security")
async def company_security(user: SignedIn, session: DbSession, svc: Svc) -> dict[str, Any]:
    row = (
        await session.execute(
            select(CompanyMember.company_id, CompanyMember.role).where(
                CompanyMember.user_id == user.id, CompanyMember.status == "active"
            )
        )
    ).first()
    if row is None or row.role not in ("owner", "admin"):
        raise AppError("FORBIDDEN", "Your role does not allow this action.", 403)
    return await _team_state(session, svc, row.company_id)


@router.patch("/company/security")
async def set_team_policy(
    body: TeamPolicyIn, request: Request, member: OwnerOnly, user: StepUp, session: DbSession, svc: Svc
) -> dict[str, Any]:
    """Owner only. Members without a factor get a grace period, then must set it up at the next sign-in."""
    cfg = await company_settings(session, member.company_id)
    since = (cfg.require_team_mfa_since if cfg.require_team_mfa else None) or now()
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    values = {
        "require_team_mfa": body.require_team_mfa,
        "require_team_mfa_since": since if body.require_team_mfa else None,
    }
    await session.execute(
        pg_insert(CompanySettings)
        .values(company_id=member.company_id, **values)
        .on_conflict_do_update(index_elements=[CompanySettings.company_id], set_={**values, "updated_at": func.now()})
    )
    await log_event(session, request, user.id, "team_policy_changed", {"require_team_mfa": body.require_team_mfa})
    return await _team_state(session, svc, member.company_id)


__all__ = ["router"]

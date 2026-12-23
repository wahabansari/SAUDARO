"""Two-step verification rules: who must use it, the step-up check, recovery codes, security events and lockout.

Supabase holds the authenticator secret and checks the six digit code. Everything else lives here: which factors a
person has (mirrored in `mfa_factors`), recovery codes (hashed with Argon2id), the audit trail, and the rules that
make a sensitive request fail without a fresh second factor.
"""

import hashlib
import ipaddress
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import ratelimit
from saudaro_api.auth.jwt import TokenUser
from saudaro_api.deps import DbSession, SignedIn, Svc
from saudaro_api.email import security_email, send_quietly
from saudaro_api.errors import AppError
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_mfa import (
    AuthSessionRow,
    CompanySettings,
    MfaAttempt,
    MfaFactor,
    MfaRecoveryCode,
    SecurityEvent,
)
from saudaro_api.services import Services

Level = Literal["required", "recommended", "optional"]

# Who must use two-step verification. One map, so a role can change without code edits.
# Values: "required", "recommended", "optional", or "company" (decided by the company's own switch).
MFA_POLICY: dict[str, str] = {
    "staff": "required",
    "store_owner_admin": "required",
    "store_team": "company",
    "importer_owner_admin": "recommended",
    "importer_team": "optional",
}

RECOVERY_CODE_COUNT = 10
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0, O, 1, I, so a printed code is easy to read
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)  # Argon2id, OWASP minimum settings


@dataclass(frozen=True)
class Policy:
    level: Level
    grace_until: datetime | None = None


def now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- devices and events
def device_of(user_agent: str) -> tuple[str, str]:
    """A short device and browser name for the Security tab. Rough on purpose: it is a hint, not an identity."""
    ua = user_agent or ""
    device = next(
        (name for pattern, name in (
            (r"iPhone|iPad", "iPhone or iPad"), (r"Android", "Android"), (r"Windows", "Windows"),
            (r"Mac OS X|Macintosh", "Mac"), (r"CrOS", "Chromebook"), (r"Linux", "Linux"),
        ) if re.search(pattern, ua)),
        "Unknown device",
    )  # fmt: skip
    browser = next(
        (name for pattern, name in (
            (r"Edg/", "Edge"), (r"OPR/|Opera", "Opera"), (r"Firefox/", "Firefox"),
            (r"Chrome/|CriOS/", "Chrome"), (r"Safari/", "Safari"),
        ) if re.search(pattern, ua)),
        "Unknown browser",
    )  # fmt: skip
    return device, browser


def coarse_ip(ip: str | None) -> str:
    """The network, not the address: /24 for IPv4 and /48 for IPv6, so a change inside one network is not "new"."""
    if not ip:
        return "unknown"
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "unknown"
    prefix = 24 if addr.version == 4 else 48
    return str(ipaddress.ip_network(f"{addr}/{prefix}", strict=False))


def device_hash(user_agent: str, ip: str | None) -> str:
    return hashlib.sha256(f"{user_agent}|{coarse_ip(ip)}".encode()).hexdigest()[:32]


def request_meta(request: Request) -> tuple[str | None, str]:
    from saudaro_api.deps import client_ip

    return client_ip(request), request.headers.get("user-agent", "")[:300]


async def log_event(
    session: AsyncSession, request: Request, user_id: str, kind: str, meta: dict[str, object] | None = None
) -> None:
    ip, agent = request_meta(request)
    await session.execute(
        insert(SecurityEvent).values(user_id=user_id, type=kind, ip=ip, user_agent=agent, meta=meta or {})
    )


async def notify(svc: Services, request: Request, email: str | None, what: str) -> None:
    """Tell the account owner about a change. The one link opens the Security tab to sign out and change the password."""
    if not email:
        return
    ip, agent = request_meta(request)
    device, browser = device_of(agent)
    base = str(svc.settings.app_base_url).rstrip("/")
    message = security_email(
        to=email,
        what=what,
        when=now().strftime("%d %b %Y, %H:%M UTC"),
        device=f"{device}, {browser}",
        place=f"network {coarse_ip(ip)}" if ip else "not known",
        link=f"{base}/account/security?secure=1",
    )
    await send_quietly(svc.mailer, message)


async def signin_alert_on(session: AsyncSession, user_id: str) -> bool:
    """The new-sign-in email is on unless the person switched it off. Every other security email is always sent."""
    from saudaro_api.models import NotificationPreference

    saved = (
        await session.execute(
            select(NotificationPreference.email_enabled).where(
                NotificationPreference.user_id == user_id, NotificationPreference.event_key == "new_signin"
            )
        )
    ).scalar_one_or_none()
    return True if saved is None else bool(saved)


# ---------------------------------------------------------------- factors and policy
async def verified_factor(session: AsyncSession, user_id: str) -> MfaFactor | None:
    return (
        (
            await session.execute(
                select(MfaFactor)
                .where(MfaFactor.user_id == user_id, MfaFactor.status == "verified")
                .order_by(MfaFactor.created_at)
            )
        )
        .scalars()
        .first()
    )


async def policy_for(session: AsyncSession, svc: Services, user_id: str) -> Policy:
    """`required`, `recommended` or `optional` for this person, from MFA_POLICY and the company's own switch."""
    policy = await _policy(session, svc, user_id)
    if policy.level == "required" and not svc.settings.mfa_enforcement:
        return Policy("recommended")  # a deployment that switched enforcement off still nudges
    return policy


async def _policy(session: AsyncSession, svc: Services, user_id: str) -> Policy:
    staff = (await session.execute(select(Profile.is_staff).where(Profile.id == user_id))).scalar_one_or_none()
    if staff:
        return Policy(MFA_POLICY["staff"])  # type: ignore[arg-type]
    row = (
        await session.execute(
            select(CompanyMember.role, Company.kind, Company.id)
            .join(Company, Company.id == CompanyMember.company_id)
            .where(CompanyMember.user_id == user_id, CompanyMember.status == "active")
        )
    ).first()
    if row is None:
        return Policy("optional")
    is_store = row.kind in ("exporter", "both")
    lead = row.role in ("owner", "admin")
    key = ("store_owner_admin" if lead else "store_team") if is_store else (
        "importer_owner_admin" if lead else "importer_team"
    )  # fmt: skip
    value = MFA_POLICY[key]
    if value != "company":
        return Policy(value)  # type: ignore[arg-type]
    cfg = await company_settings(session, row.id)
    if not cfg.require_team_mfa:
        return Policy("optional")
    since = cfg.require_team_mfa_since or now()
    grace_until = since + timedelta(days=svc.settings.mfa_team_grace_days)
    return Policy("required", None) if now() >= grace_until else Policy("recommended", grace_until)


async def company_settings(session: AsyncSession, company_id: str) -> CompanySettings:
    row = (
        await session.execute(select(CompanySettings).where(CompanySettings.company_id == company_id))
    ).scalar_one_or_none()
    return row or CompanySettings(company_id=company_id, require_team_mfa=False)


def mfa_required_error() -> AppError:
    return AppError("mfa_required", "Confirm it is you with the code from your authenticator app.", 403)


def setup_required_error() -> AppError:
    return AppError("mfa_setup_required", "Set up two-step verification before doing this.", 403)


def fresh_second_factor(user: TokenUser, max_age_minutes: int) -> bool:
    """aal2, and the newest authenticator-app check is recent enough."""
    if user.aal != "aal2":
        return False
    checked = max((ts for method, ts in user.amr if method == "totp"), default=0)
    return time.time() - checked <= max_age_minutes * 60


async def require_step_up(user: SignedIn, session: DbSession, svc: Svc) -> TokenUser:
    """Dependency for sensitive requests. Without a factor it only blocks people whose policy says `required`."""
    if await verified_factor(session, user.id) is None:
        if (await policy_for(session, svc, user.id)).level == "required":
            raise setup_required_error()
        return user
    if not fresh_second_factor(user, svc.settings.mfa_stepup_minutes):
        raise mfa_required_error()
    return user


StepUp = Annotated[TokenUser, Depends(require_step_up)]


async def require_enrolled_if_required(session: AsyncSession, svc: Services, user_id: str) -> None:
    """Used before a store goes live: people who must use two-step cannot skip setting it up."""
    if (
        await verified_factor(session, user_id) is None
        and (await policy_for(session, svc, user_id)).level == "required"
    ):
        raise setup_required_error()


# ---------------------------------------------------------------- attempts and lockout
async def count_attempt(
    session: AsyncSession, request: Request, user_id: str, kind: Literal["totp", "recovery"]
) -> None:
    """Counts one try before the code is checked (so parallel guesses cannot outrun the lock). Raises 429 when locked."""
    ip, _ = request_meta(request)
    by_user, by_ip = (
        (ratelimit.MFA_FAILS_USER, ratelimit.MFA_FAILS_IP)
        if kind == "totp"
        else (ratelimit.RECOVERY_FAILS_USER, ratelimit.RECOVERY_FAILS_IP)
    )
    waits = [await ratelimit.hit(session, by_user, user_id)]
    if ip:
        waits.append(await ratelimit.hit(session, by_ip, ip))
    await session.commit()
    if (wait := max((w for w in waits if w is not None), default=None)) is not None:
        raise ratelimit.rate_limited(wait)


async def record_attempt(
    session: AsyncSession,
    svc: Services,
    request: Request,
    user_id: str,
    email: str | None,
    kind: Literal["totp", "recovery"],
    *,
    success: bool,
) -> None:
    ip, _ = request_meta(request)
    await session.execute(insert(MfaAttempt).values(user_id=user_id, ip=ip, kind=kind, success=success))
    by_user, by_ip = (
        (ratelimit.MFA_FAILS_USER, ratelimit.MFA_FAILS_IP)
        if kind == "totp"
        else (ratelimit.RECOVERY_FAILS_USER, ratelimit.RECOVERY_FAILS_IP)
    )
    if success:
        await ratelimit.clear(session, by_user, user_id)
        if ip:
            await ratelimit.clear(session, by_ip, ip)
        return
    if await ratelimit.seconds_locked(session, by_user, user_id) is not None:  # this wrong code started the lock
        await log_event(session, request, user_id, "mfa_locked", {"kind": kind})
        await session.commit()
        await notify(svc, request, email, "Too many wrong codes. Two-step verification is locked for 15 minutes.")
    await session.commit()


def wrong_code() -> AppError:
    return AppError("MFA_CODE_INVALID", "That code did not work. Check the time on your phone and try again.", 400)


# ---------------------------------------------------------------- recovery codes
def _new_code() -> str:
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _normal(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


async def make_recovery_codes(session: AsyncSession, user_id: str) -> list[str]:
    """Replaces the old set with 10 new codes. Only the Argon2id hashes are stored; the plain codes are returned once."""
    plain = [_new_code() for _ in range(RECOVERY_CODE_COUNT)]
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))
    await session.execute(
        insert(MfaRecoveryCode), [{"user_id": user_id, "code_hash": _hasher.hash(_normal(c))} for c in plain]
    )
    return plain


async def recovery_codes_left(session: AsyncSession, user_id: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(MfaRecoveryCode)
                .where(MfaRecoveryCode.user_id == user_id, MfaRecoveryCode.used_at.is_(None))
            )
        ).scalar_one()
    )


async def spend_recovery_code(session: AsyncSession, user_id: str, code: str) -> bool:
    """True when the code matches an unused one, which is then marked used. Each code can work once."""
    candidate = _normal(code)
    rows = (
        await session.execute(
            select(MfaRecoveryCode.id, MfaRecoveryCode.code_hash)
            .where(MfaRecoveryCode.user_id == user_id, MfaRecoveryCode.used_at.is_(None))
            .with_for_update()
        )
    ).all()
    hit: str | None = None
    for row in rows:  # no early exit, so the time taken does not say which position matched
        try:
            if _hasher.verify(row.code_hash, candidate) and hit is None:
                hit = row.id
        except (VerificationError, InvalidHashError):
            continue
    if hit is None:
        return False
    await session.execute(update(MfaRecoveryCode).where(MfaRecoveryCode.id == hit).values(used_at=func.now()))
    return True


# ---------------------------------------------------------------- sessions
async def is_new_device(session: AsyncSession, user_id: str, digest: str) -> bool:
    """New only if this person has signed in before from somewhere else (the very first sign-in is not "new")."""
    known = (
        await session.execute(
            select(func.count())
            .select_from(AuthSessionRow)
            .where(AuthSessionRow.user_id == user_id, AuthSessionRow.device_hash == digest)
        )
    ).scalar_one()
    seen_events = (
        await session.execute(
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.user_id == user_id, SecurityEvent.meta["device_hash"].astext == digest)
        )
    ).scalar_one()
    if known or seen_events:
        return False
    anything = (
        await session.execute(select(func.count()).select_from(AuthSessionRow).where(AuthSessionRow.user_id == user_id))
    ).scalar_one()
    earlier_events = (
        await session.execute(
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.user_id == user_id, SecurityEvent.type == "login_new_device")
        )
    ).scalar_one()
    return bool(anything or earlier_events)


async def touch_session(session: AsyncSession, request: Request, user_id: str, session_id: str | None) -> None:
    if not session_id:
        return
    ip, agent = request_meta(request)
    device, browser = device_of(agent)
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    statement = pg_insert(AuthSessionRow).values(
        user_id=user_id,
        session_id=session_id,
        device_hash=device_hash(agent, ip),
        device=device,
        browser=browser,
        ip=ip,
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[AuthSessionRow.user_id, AuthSessionRow.session_id], set_={"last_seen_at": func.now()}
        )
    )

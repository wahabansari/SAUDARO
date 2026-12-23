"""Referral programme (docs/backend-module5.md sections 4 and 5.8): codes, invitations, counting and rewards.

An invited company counts once staff have verified it, and only when it is a genuinely different business.
Invited addresses are stored encrypted, and compared only through a keyed hash."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.config import Settings
from saudaro_api.errors import AppError
from saudaro_api.logging import get_logger
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m5 import EmailSuppression, PlanGrant, Referral, ReferralCode, ReferralReward
from saudaro_api.notify import notify
from saudaro_api.security import keyed_hash
from saudaro_api.services import Services

log = get_logger(__name__)

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
EMAILS_PER_DAY = 20
EMAILS_PER_CALL = 10
OPEN_LIMIT = 200
REINVITE_DAYS = 30
REVERSAL_DAYS = 90
OPTOUT_DAYS = 60
MAX_REMINDERS = 2
REMINDER_GAP_DAYS = 3
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "aol.com", "live.com"}
DISPOSABLE = {"mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "yopmail.com", "trashmail.com"}
MILESTONES: tuple[tuple[int, tuple[tuple[str, str | None, int], ...]], ...] = (
    (3, (("pro_month", "pro", 1),)),
    (10, (("pro_6_months", "pro", 6), ("featured_week", None, 0))),
    (25, (("business_year", "business", 12), ("partner_badge", None, 0))),
)
DAYS_PER_MONTH = 30


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


async def code_of(session: AsyncSession, company_id: str) -> str:
    row = (
        await session.execute(select(ReferralCode.code).where(ReferralCode.company_id == company_id))
    ).scalar_one_or_none()
    if row:
        return str(row)
    for _ in range(5):
        code = new_code()
        taken = (await session.execute(select(ReferralCode.code).where(ReferralCode.code == code))).first()
        if not taken:
            session.add(ReferralCode(company_id=company_id, code=code))
            await session.flush()
            return code
    raise AppError("CONFLICT", "Please try again.", 409)


def invite_hash(svc: Services, email: str) -> str:
    return keyed_hash(svc.settings.hash_secret, "email", email.strip().lower())


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'•' * 3}@{domain}"


def optout_token(settings: Settings, email_hash: str) -> str:
    return str(_signer(settings).dumps({"h": email_hash}))


def read_optout(svc: Services, token: str) -> str:
    try:
        data = _signer(svc.settings).loads(token, max_age=OPTOUT_DAYS * 86400)
    except BadData:
        raise AppError("AUTH_LINK_INVALID", "This link has expired or was already used.", 400) from None
    return str(data["h"])


def _signer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.field_enc_keys.get_secret_value(), salt="saudaro-optout")


# ------------------------------------------------------------------ invitations
async def invite(
    session: AsyncSession, svc: Services, company_id: str, user_id: str, emails: list[str]
) -> dict[str, int]:  # fmt: skip
    """The caller gets counts only: it can never tell whether an address already has an account (section 6.4)."""
    since = datetime.now(UTC) - timedelta(days=1)
    sent_today = int(
        (
            await session.execute(
                select(func.count()).where(
                    Referral.company_id == company_id, Referral.channel == "email", Referral.created_at > since
                )
            )
        ).scalar_one()
    )
    open_now = int(
        (
            await session.execute(
                select(func.count()).where(Referral.company_id == company_id, Referral.status == "invited")
            )
        ).scalar_one()
    )
    if sent_today + len(emails) > EMAILS_PER_DAY or open_now + len(emails) > OPEN_LIMIT:
        raise AppError("INVITE_RATE", "You can invite 20 people a day and keep 200 invitations open.", 429)
    own = {
        str(e).lower()
        for e in (
            await session.execute(
                select(Profile.email)
                .join(CompanyMember, CompanyMember.user_id == Profile.id)
                .where(CompanyMember.company_id == company_id)
            )
        ).scalars()
        if e
    }
    queued = skipped = 0
    for email in dict.fromkeys(e.strip().lower() for e in emails):
        digest = invite_hash(svc, email)
        domain = email.rpartition("@")[2]
        recent = (
            await session.execute(
                select(Referral.id).where(
                    Referral.company_id == company_id,
                    Referral.email_hash == digest,
                    Referral.created_at > datetime.now(UTC) - timedelta(days=REINVITE_DAYS),
                    Referral.status != "cancelled",
                )
            )
        ).first()
        suppressed = (
            await session.execute(select(EmailSuppression.email_hash).where(EmailSuppression.email_hash == digest))
        ).first()
        registered = (await session.execute(select(Profile.id).where(func.lower(Profile.email) == email))).first()
        if recent or suppressed or registered or email in own or domain in DISPOSABLE:
            skipped += 1
            continue
        row = Referral(
            company_id=company_id, created_by=user_id, channel="email", email_hash=digest, sent_at=datetime.now(UTC),
            email_enc=svc.crypto.encrypt(email, context=f"invite:{company_id}"),
        )  # fmt: skip
        session.add(row)
        await session.flush()
        session.add(Outbox(kind="referral.invite", payload={"invitation_id": row.id}))
        queued += 1
    await session.flush()
    return {"queued": queued, "skipped": skipped}


async def remind(session: AsyncSession, row: Referral) -> bool:
    """One more email for an open invitation: at most twice, three days apart."""
    now = datetime.now(UTC)
    if row.status != "invited" or row.channel != "email" or row.reminder_count >= MAX_REMINDERS:
        return False
    if row.last_reminder_at and row.last_reminder_at > now - timedelta(days=REMINDER_GAP_DAYS):
        return False
    row.reminder_count, row.last_reminder_at = row.reminder_count + 1, now
    session.add(Outbox(kind="referral.invite", payload={"invitation_id": row.id, "reminder": True}))
    await session.flush()
    return True


async def opt_out(session: AsyncSession, email_hash: str) -> None:
    exists = (
        await session.execute(select(EmailSuppression.email_hash).where(EmailSuppression.email_hash == email_hash))
    ).first()
    if not exists:
        session.add(EmailSuppression(email_hash=email_hash, reason="opt_out"))
    await session.execute(
        update(Referral)
        .where(Referral.email_hash == email_hash, Referral.status == "invited")
        .values(status="cancelled")
    )
    await session.flush()


# ------------------------------------------------------------------ sign-up and counting
async def attach_referral(session: AsyncSession, svc: Services, company_id: str, email: str, code: str | None) -> None:
    """Called inside sign-up. An unknown code is ignored: sign-up never fails because of a referral."""
    if not code:
        return
    owner = (
        await session.execute(select(ReferralCode.company_id).where(ReferralCode.code == code.strip().upper()))
    ).scalar_one_or_none()
    if owner is None or owner == company_id:
        return
    await session.execute(update(Company).where(Company.id == company_id).values(referred_by_code=code.strip().upper()))
    row = (
        await session.execute(
            select(Referral).where(
                Referral.company_id == owner,
                Referral.email_hash == invite_hash(svc, email),
                Referral.status == "invited",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = Referral(company_id=owner, created_by=owner, channel="link")
        session.add(row)
    row.status, row.invited_company_id, row.joined_at = "joined", company_id, datetime.now(UTC)
    await session.flush()
    await notify(session, [owner], "referral.joined", {})


async def _tax(svc: Services, company: Company) -> str | None:
    if company.tax_no_enc is None:
        return None
    try:
        return svc.crypto.decrypt(company.tax_no_enc, context=f"company:{company.id}:tax_no").strip().lower()
    except Exception:
        return None


async def _owner(session: AsyncSession, company_id: str) -> Profile | None:
    return (
        await session.execute(
            select(Profile).join(CompanyMember, CompanyMember.user_id == Profile.id)
            .where(CompanyMember.company_id == company_id, CompanyMember.role == "owner").limit(1)
        )
    ).scalar_one_or_none()  # fmt: skip


async def same_party(session: AsyncSession, svc: Services, a: str, b: str) -> bool:
    """Same tax number, same phone or the same company e-mail domain: it is one business inviting itself."""
    ca = (await session.execute(select(Company).where(Company.id == a))).scalar_one()
    cb = (await session.execute(select(Company).where(Company.id == b))).scalar_one()
    ta, tb = await _tax(svc, ca), await _tax(svc, cb)
    if ta and ta == tb:
        return True
    oa, ob = await _owner(session, a), await _owner(session, b)
    if oa and ob:
        if oa.phone and oa.phone == ob.phone:
            return True
        da, db = (oa.email or "").rpartition("@")[2].lower(), (ob.email or "").rpartition("@")[2].lower()
        if da and da == db and da not in FREE_MAIL:
            return True
    return False


async def on_verified(session: AsyncSession, svc: Services, company_id: str) -> None:
    rows = (
        await session.execute(select(Referral).where(Referral.invited_company_id == company_id, Referral.status == "joined").with_for_update())
    ).scalars().all()  # fmt: skip
    for row in rows:
        row.status, row.verified_at = "verified", datetime.now(UTC)
        row.counted = not await same_party(session, svc, row.company_id, company_id)
        await session.flush()
        if row.counted:
            await notify(session, [row.company_id], "referral.verified", {})
            await evaluate(session, row.company_id)


async def on_suspended(session: AsyncSession, company_id: str) -> None:
    rows = (
        await session.execute(select(Referral).where(Referral.invited_company_id == company_id, Referral.counted.is_(True)))
    ).scalars().all()  # fmt: skip
    for row in rows:
        if row.verified_at and row.verified_at > datetime.now(UTC) - timedelta(days=REVERSAL_DAYS):
            row.counted = False
            await session.flush()
            await evaluate(session, row.company_id)


async def on_first_deal(session: AsyncSession, company_id: str) -> None:
    await session.execute(
        update(Referral)
        .where(Referral.invited_company_id == company_id, Referral.status == "verified")
        .values(status="first_deal", first_deal_at=datetime.now(UTC))
    )


async def counted(session: AsyncSession, company_id: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).where(Referral.company_id == company_id, Referral.counted.is_(True))
            )
        ).scalar_one()
    )


async def evaluate(session: AsyncSession, company_id: str) -> int:
    """Gives the rewards for the milestones reached and reverses the ones that no longer hold. Returns new rewards."""
    count = await counted(session, company_id)
    have = {
        (r.milestone, r.reward_type): r
        for r in (
            await session.execute(
                select(ReferralReward).where(ReferralReward.company_id == company_id).with_for_update()
            )
        ).scalars()
    }
    gave = 0
    for milestone, rewards in MILESTONES:
        for reward_type, plan, months in rewards:
            current = have.get((milestone, reward_type))
            if count >= milestone and current is None:
                grant_id = None
                if plan:
                    now = datetime.now(UTC)
                    grant = PlanGrant(company_id=company_id, plan_code=plan, source="referral", starts_at=now,
                                      ends_at=now + timedelta(days=DAYS_PER_MONTH * months), note=f"Referral milestone {milestone}")  # fmt: skip
                    session.add(grant)
                    await session.flush()
                    grant_id = grant.id
                session.add(ReferralReward(company_id=company_id, milestone=milestone, reward_type=reward_type, grant_id=grant_id,
                                           status="applied"))  # fmt: skip
                gave += 1
            elif count < milestone and current is not None and current.status != "reversed":
                current.status = "reversed"
                if current.grant_id:
                    await session.execute(
                        update(PlanGrant).where(PlanGrant.id == current.grant_id).values(ends_at=datetime.now(UTC))
                    )
    await session.flush()
    if gave:
        await notify(session, [company_id], "referral.reward", {})
    return gave


async def summary(session: AsyncSession, company_id: str) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Referral.status, Referral.counted, func.count())
            .where(Referral.company_id == company_id)
            .group_by(Referral.status, Referral.counted)
        )
    ).all()
    by: dict[str, int] = {}
    for status, _, n in rows:
        by[status] = by.get(status, 0) + int(n)
    count = await counted(session, company_id)
    rewards = (
        (
            await session.execute(
                select(ReferralReward).where(ReferralReward.company_id == company_id).order_by(ReferralReward.earned_at)
            )
        )
        .scalars()
        .all()
    )
    return {
        "counted": count, "by_status": by,
        "milestones": [{"at": m, "reached": count >= m, "rewards": [r[0] for r in rs]} for m, rs in MILESTONES],
        "next_milestone": next((m for m, _ in MILESTONES if count < m), None),
        "rewards": [{"milestone": r.milestone, "type": r.reward_type, "status": r.status, "earned_at": r.earned_at} for r in rewards],
    }  # fmt: skip

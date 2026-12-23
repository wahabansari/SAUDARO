"""Daily job: warn before certificates and verification run out, then expire them. Safe to run twice in a day.

Run as `python -m saudaro_api.jobs.expiry`. A reminder is stored in `expiry_reminders` before it is sent, so a second
run (or a crash and restart) never sends it again.
"""

import asyncio
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import audit
from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.email import ConsoleMailer, Email, Mailer, ResendMailer, send_quietly
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_m2 import (
    CertificationType,
    ExpiryReminder,
    StoreCertificate,
    VerificationEvent,
)

log = get_logger(__name__)
REMINDER_DAYS = (30, 7)


async def _owners(session: AsyncSession, company_id: str) -> list[str]:
    rows = await session.execute(
        select(Profile.email)
        .join(CompanyMember, CompanyMember.user_id == Profile.id)
        .where(
            CompanyMember.company_id == company_id,
            CompanyMember.status == "active",
            CompanyMember.role.in_(("owner", "admin")),
            Profile.email.is_not(None),
        )
    )
    return [e for (e,) in rows.all() if e]


async def _first_time(session: AsyncSession, subject_id: str, days: int, expiry: date) -> bool:
    """True only the first time this reminder is recorded."""
    stmt = (
        pg_insert(ExpiryReminder)
        .values(subject_id=subject_id, days_before=days, expiry_date=expiry)
        .on_conflict_do_nothing()
        .returning(ExpiryReminder.subject_id)
    )
    return (await session.execute(stmt)).first() is not None


def _message(to: str, what: str, days: int, expiry: date) -> Email:
    when = f"in {days} days ({expiry:%d %b %Y})"
    text_body = f"Your {what} runs out {when}. Upload a renewed paper in SAUDARO so your badge stays on your store."
    return Email(to, f"Your {what} runs out in {days} days", text_body, f"<p>{text_body}</p>")


async def run(database: Database, mailer: Mailer, today: date | None = None) -> dict[str, int]:
    today = today or datetime.now(UTC).date()
    sent = 0
    outbox: list[Email] = []
    async with database.sessionmaker() as session, session.begin():
        for days in REMINDER_DAYS:
            target = today + timedelta(days=days)
            certs = (
                await session.execute(
                    select(StoreCertificate.id, StoreCertificate.company_id, CertificationType.name)
                    .join(CertificationType, CertificationType.id == StoreCertificate.certification_type_id)
                    .where(StoreCertificate.valid_to == target, StoreCertificate.status.in_(("pending", "checked")))
                )
            ).all()
            for cert_id, company_id, name in certs:
                if await _first_time(session, cert_id, days, target):
                    outbox += [
                        _message(to, f"{name} certificate", days, target) for to in await _owners(session, company_id)
                    ]
            companies = (
                (
                    await session.execute(
                        select(Company.id).where(Company.verified_until == target, Company.verification_level >= 2)
                    )
                )
                .scalars()
                .all()
            )
            for company_id in companies:
                if await _first_time(session, company_id, days, target):
                    outbox += [_message(to, "verification", days, target) for to in await _owners(session, company_id)]
        expired = await session.execute(
            update(StoreCertificate)
            .where(StoreCertificate.valid_to < today, StoreCertificate.status.in_(("pending", "checked")))
            .values(status="expired")
        )
        lapsed = (
            await session.execute(
                select(Company.id, Company.verification_level).where(
                    Company.verified_until < today, Company.verification_level >= 2
                )
            )
        ).all()
        for company_id, level in lapsed:
            await session.execute(text("SELECT app.set_company_level(:c, 1, NULL)"), {"c": company_id})
            await session.execute(
                insert(VerificationEvent).values(
                    company_id=company_id, level_from=level, level_to=1, reason="Verification expired"
                )
            )
            await audit.write(
                session,
                audit.VERIFICATION_LEVEL_CHANGED,
                company_id=company_id,
                metadata={"from": level, "to": 1, "why": "expired"},
            )
            outbox += [_message(to, "verification", 0, today) for to in await _owners(session, company_id)]
    for message in outbox:  # after the commit: a failed mail never undoes the bookkeeping
        await send_quietly(mailer, message)
        sent += 1
    return {
        "reminders_sent": sent,
        "certificates_expired": getattr(expired, "rowcount", 0) or 0,
        "levels_dropped": len(lapsed),
    }


def build_mailer(settings: Settings) -> Mailer:
    if settings.email_provider == "resend" and settings.email_api_key is not None:
        return ResendMailer(httpx.AsyncClient(), settings.email_api_key.get_secret_value(), settings.email_from)
    return ConsoleMailer()


async def main() -> None:
    configure_logging()
    settings = get_settings()
    database = Database(settings.database_url.get_secret_value())
    try:
        log.info("expiry_job_done", **await run(database, build_mailer(settings)))
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

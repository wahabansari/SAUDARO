"""Scheduled work for threads, offers and notifications (doc section 7). Each job is idempotent and takes a Postgres
advisory lock by its name, so two overlapping runs cannot work on the same rows.

Run as `python -m saudaro_api.jobs.chat_jobs <name>`; names: expire_offers, expiry_reminders, send_emails,
unread_email_check, rfq_digest, cleanup_thread_events, cleanup_orphan_files, outbox_dispatch.
"""

import asyncio
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.chat_core import offer_event, other_of, system_message
from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.email import ConsoleMailer, Mailer, ResendMailer, notification_email
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models import NotificationPreference, Profile
from saudaro_api.models_chat import (
    EmailOutbox,
    IdempotencyKey,
    Message,
    Notification,
    Offer,
    Outbox,
    ReminderSent,
    Thread,
    ThreadAttachment,
    ThreadEvent,
    ThreadMember,
)
from saudaro_api.models_m3 import Quotation, Rfq, RfqAttachment
from saudaro_api.notify import KINDS, company_name, notify, queue_email
from saudaro_api.storage import DEAL_BUCKET, Storage, SupabaseStorage

log = get_logger(__name__)
RETRY_MINUTES = (1, 5, 30)
UNREAD_EMAIL_AFTER_MINUTES = 10
OFFER_REMINDER_HOURS = 6
RFQ_REMINDER_HOURS = 24
ORPHAN_AFTER = timedelta(hours=24)
# A handler runs inside the dispatcher's transaction (one savepoint per row), so its writes and the
# `dispatched_at` mark stand or fall together. Module 4 registers `deal.agreed` here.
Handler = Callable[[AsyncSession, dict[str, Any]], Awaitable[None]]
HANDLERS: dict[str, Handler] = {}
MAX_OUTBOX_ATTEMPTS = 10


async def _locked(session: AsyncSession, name: str) -> bool:
    got = await session.execute(text("SELECT pg_try_advisory_xact_lock(hashtext(:name))"), {"name": name})
    return bool(got.scalar_one())


# ------------------------------------------------------------------ offers
async def expire_offers(database: Database) -> int:
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "expire_offers"):
            return 0
        due = (
            (
                await session.execute(
                    select(Offer)
                    .where(Offer.status == "pending", Offer.valid_until < func.now())
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for offer in due:
            offer.status = "expired"
            await session.flush()
            thread = (await session.execute(select(Thread).where(Thread.id == offer.thread_id))).scalar_one()
            await system_message(session, thread, "Offer expired")
            await offer_event(session, thread, offer)
        return len(due)


async def expiry_reminders(database: Database) -> int:
    """`rfq.expiring` 24 hours before the deadline and `offer.expiring` 6 hours before, once per item."""
    sent = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "expiry_reminders"):
            return 0
        rfqs = (
            await session.execute(
                select(Rfq.id, Rfq.buyer_company_id).where(
                    Rfq.status == "open",
                    Rfq.quotes_due_at > func.now(),
                    Rfq.quotes_due_at < func.now() + timedelta(hours=RFQ_REMINDER_HOURS),
                    ~select(ReminderSent.ref)
                    .where(ReminderSent.kind == "rfq.expiring", ReminderSent.ref == Rfq.id)
                    .exists(),
                )
            )
        ).all()
        for rfq_id, buyer in rfqs:
            session.add(ReminderSent(kind="rfq.expiring", ref=rfq_id))
            await notify(session, [buyer], "rfq.expiring", {"rfq_id": rfq_id})
            sent += 1
        offers = (
            await session.execute(
                select(Offer, Thread)
                .join(Thread, Thread.id == Offer.thread_id)
                .where(
                    Offer.status == "pending",
                    Offer.valid_until > func.now(),
                    Offer.valid_until < func.now() + timedelta(hours=OFFER_REMINDER_HOURS),
                    ~select(ReminderSent.ref)
                    .where(ReminderSent.kind == "offer.expiring", ReminderSent.ref == Offer.id)
                    .exists(),
                )
            )
        ).all()
        for offer, thread in offers:
            session.add(ReminderSent(kind="offer.expiring", ref=offer.id))
            await notify(
                session,
                [other_of(thread, offer.from_company_id)],
                "offer.expiring",
                {"thread_id": thread.id, "offer_id": offer.id},
            )
            sent += 1
    return sent


# ------------------------------------------------------------------ email
async def send_emails(database: Database, mailer: Mailer, base_url: str, now: datetime | None = None) -> int:
    """Up to 100 queued rows a run. Failures retry after 1, 5 and 30 minutes, then the row is marked failed."""
    sent = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "send_emails"):
            return 0
        rows = (
            (
                await session.execute(
                    select(EmailOutbox)
                    .where(EmailOutbox.status == "queued", EmailOutbox.send_after <= func.now())
                    .order_by(EmailOutbox.send_after)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            address = (
                await session.execute(select(Profile.email).where(Profile.id == row.user_id))
            ).scalar_one_or_none()
            if not address:
                row.status = "failed"
                continue
            title = _title(row)
            link = f"{base_url.rstrip('/')}{row.data.get('link') or '/notifications'}"
            manage = f"{base_url.rstrip('/')}/notifications"
            try:
                await mailer.send(notification_email(to=address, title=title, link=link, manage=manage))
            except Exception as exc:
                row.attempts += 1
                log.warning("email_send_failed", template=row.template, attempts=row.attempts, error=type(exc).__name__)
                if row.attempts >= len(RETRY_MINUTES):
                    row.status = "failed"
                else:
                    row.send_after = (now or datetime.now(UTC)) + timedelta(minutes=RETRY_MINUTES[row.attempts - 1])
                continue
            row.status = "sent"
            row.sent_at = datetime.now(UTC)
            sent += 1
    return sent


def _title(row: EmailOutbox) -> str:
    if row.template == "rfq.digest":
        count = int(row.data.get("count") or 0)
        return f"{count} more RFQs match your store"
    spec = KINDS.get(row.template)
    return spec.title({"name": row.data.get("name")}) if spec else "You have a new notification"


async def unread_email_check(database: Database) -> int:
    """One email per thread for a message that stayed unread for 10 minutes, if the person wants message emails."""
    queued = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "unread_email_check"):
            return 0
        rows = (
            await session.execute(
                text(
                    """
                    SELECT t.id AS thread_id, cm.user_id, cm.company_id, max(m.id) AS newest, min(m.sender_company_id::text) AS sender
                    FROM app.messages m
                    JOIN app.threads t ON t.id = m.thread_id
                    JOIN app.company_members cm ON cm.status = 'active' AND cm.role IN ('owner','admin','sales')
                      AND cm.company_id IN (t.buyer_company_id, t.seller_company_id) AND cm.company_id <> m.sender_company_id
                    LEFT JOIN app.thread_members tm ON tm.thread_id = t.id AND tm.user_id = cm.user_id
                    WHERE m.sender_company_id IS NOT NULL AND m.hidden_at IS NULL
                      AND m.created_at < now() - make_interval(mins => :mins) AND m.created_at > now() - interval '7 days'
                      AND m.id > GREATEST(COALESCE(tm.last_read_message_id, 0), COALESCE(tm.emailed_message_id, 0))
                      AND COALESCE(tm.muted, false) = false
                    GROUP BY t.id, cm.user_id, cm.company_id
                    """
                ),
                {"mins": UNREAD_EMAIL_AFTER_MINUTES},
            )
        ).all()
        for r in rows:
            member = await session.get(ThreadMember, (r.thread_id, r.user_id))
            if member is None:
                member = ThreadMember(thread_id=r.thread_id, user_id=r.user_id, company_id=r.company_id)
                session.add(member)
            member.emailed_message_id = r.newest
            await session.flush()
            wants = (
                await session.execute(
                    select(NotificationPreference.email_enabled).where(
                        NotificationPreference.user_id == r.user_id, NotificationPreference.event_key == "messages"
                    )
                )
            ).scalar_one_or_none()
            if wants is False:
                continue
            await queue_email(
                session,
                r.user_id,
                "thread.message",
                {"name": await company_name(session, r.sender), "link": f"/chats/{r.thread_id}"},
            )
            queued += 1
    return queued


async def rfq_digest(database: Database) -> int:
    """One email per person for the RFQ matches that did not fit the daily email cap."""
    users = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "rfq_digest"):
            return 0
        rows = (
            await session.execute(
                select(EmailOutbox.user_id, func.count())
                .where(EmailOutbox.status == "digest")
                .group_by(EmailOutbox.user_id)
            )
        ).all()
        for user_id, count in rows:
            session.add(
                EmailOutbox(user_id=user_id, template="rfq.digest", data={"count": int(count), "link": "/seller/rfqs"})
            )
            await session.execute(
                update(EmailOutbox)
                .where(EmailOutbox.user_id == user_id, EmailOutbox.status == "digest")
                .values(status="sent", sent_at=func.now())
            )
            users += 1
    return users


# ------------------------------------------------------------------ housekeeping
async def cleanup_thread_events(database: Database) -> dict[str, int]:
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "cleanup_thread_events"):
            return {}
        events = await session.execute(
            delete(ThreadEvent).where(ThreadEvent.created_at < func.now() - timedelta(days=7))
        )
        masked = await session.execute(
            update(Message)
            .where(Message.original_body.is_not(None), Message.created_at < func.now() - timedelta(days=30))
            .values(original_body=None)
        )
        keys = await session.execute(
            delete(IdempotencyKey).where(IdempotencyKey.created_at < func.now() - timedelta(hours=24))
        )
        notes = await session.execute(
            delete(Notification).where(Notification.created_at < func.now() - timedelta(days=90))
        )
        mails = await session.execute(
            delete(EmailOutbox).where(
                EmailOutbox.status.in_(("sent", "failed")), EmailOutbox.created_at < func.now() - timedelta(days=30)
            )
        )
        reminders = await session.execute(
            delete(ReminderSent).where(ReminderSent.sent_at < func.now() - timedelta(days=60))
        )
        counts = {
            "events": events.rowcount,  # type: ignore[attr-defined]
            "masked_originals": masked.rowcount,  # type: ignore[attr-defined]
            "idempotency_keys": keys.rowcount,  # type: ignore[attr-defined]
            "notifications": notes.rowcount,  # type: ignore[attr-defined]
            "emails": mails.rowcount,  # type: ignore[attr-defined]
            "reminders": reminders.rowcount,  # type: ignore[attr-defined]
        }
    return counts


async def cleanup_orphan_files(database: Database, storage: Storage, now: datetime | None = None) -> int:
    """Files in `deal-files` that no row points to, after a full day (an upload in progress is safe)."""
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session:
        known = set((await session.execute(select(RfqAttachment.file_path))).scalars())
        known |= set((await session.execute(select(ThreadAttachment.file_path))).scalars())
        known |= {p for p in (await session.execute(select(Quotation.file_path))).scalars() if p}
        known |= await _order_jobs().order_file_keys(session)
        from saudaro_api.jobs import m5_jobs

        known |= await m5_jobs.m5_file_keys(session)
    stale = [
        o.path
        for o in await storage.list_objects(DEAL_BUCKET)
        if o.path not in known and o.created_at and now - o.created_at > ORPHAN_AFTER
    ]
    await storage.delete(DEAL_BUCKET, stale)
    return len(stale)


async def outbox_dispatch(database: Database, now: datetime | None = None) -> int:
    """Hands each outbox row to its handler exactly once. Rows with no handler yet wait. A failing row is retried
    with a growing delay and, after 10 tries, parked as a dead letter that staff can see and retry by hand."""
    done = 0
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "outbox_dispatch"):
            return 0
        rows = (
            (
                await session.execute(
                    select(Outbox)
                    .where(
                        Outbox.dispatched_at.is_(None),
                        Outbox.dead_at.is_(None),
                        or_(Outbox.next_attempt_at.is_(None), Outbox.next_attempt_at <= now),
                    )
                    .order_by(Outbox.id)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            handler = HANDLERS.get(row.kind)
            if handler is None:
                continue
            try:
                async with session.begin_nested():
                    await handler(session, dict(row.payload))
            except Exception as exc:
                row.attempts += 1
                row.last_error = f"{type(exc).__name__}: {exc}"[:500]
                if row.attempts >= MAX_OUTBOX_ATTEMPTS:
                    row.dead_at = now
                else:
                    row.next_attempt_at = now + timedelta(minutes=2**row.attempts)
                log.warning("outbox_failed", kind=row.kind, attempts=row.attempts, error=type(exc).__name__)
                continue
            row.dispatched_at = now
            done += 1
    return done


# ------------------------------------------------------------------ entry point
def _order_jobs() -> Any:
    from saudaro_api.jobs import order_jobs

    return order_jobs


def _m5_jobs() -> Any:
    from saudaro_api.jobs import m5_jobs

    return m5_jobs


def _m6_jobs() -> Any:
    from saudaro_api.jobs import m6_jobs

    return m6_jobs


def _mailer(settings: Settings, client: httpx.AsyncClient) -> Mailer:
    if settings.email_provider == "resend" and settings.email_api_key:
        return ResendMailer(client, settings.email_api_key.get_secret_value(), settings.email_from)
    return ConsoleMailer()


async def main(name: str, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    configure_logging()
    database = Database(settings.database_url.get_secret_value())
    try:
        async with httpx.AsyncClient() as client:
            match name:
                case "expire_offers":
                    result: Any = await expire_offers(database)
                case "expiry_reminders":
                    result = await expiry_reminders(database)
                case "send_emails":
                    result = await send_emails(database, _mailer(settings, client), str(settings.app_base_url))
                case "unread_email_check":
                    result = await unread_email_check(database)
                case "rfq_digest":
                    result = await rfq_digest(database)
                case "cleanup_thread_events":
                    result = await cleanup_thread_events(database)
                case "cleanup_orphan_files":
                    result = await cleanup_orphan_files(database, SupabaseStorage(client, settings))
                case "outbox_dispatch":
                    from saudaro_api.jobs import m5_jobs, m6_jobs, order_jobs

                    order_jobs.install_handlers(settings)
                    m5_jobs.install_handlers(settings, _mailer(settings, client))
                    m6_jobs.install_handlers(settings, _mailer(settings, client), SupabaseStorage(client, settings))
                    result = await outbox_dispatch(database)
                case name if name in _order_jobs().JOBS:
                    result = await _order_jobs().JOBS[name](database)
                case name if name in _m5_jobs().JOBS:
                    result = await _m5_jobs().JOBS[name](database)
                case name if name in _m6_jobs().JOBS:
                    result = await _m6_jobs().JOBS[name](database)
                case name if name in _m6_jobs().STORAGE_JOBS:
                    result = await _m6_jobs().STORAGE_JOBS[name](database, SupabaseStorage(client, settings))
                case _:
                    raise SystemExit(f"unknown job: {name}")
            log.info("chat_job_done", job=name, changed=result)
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))

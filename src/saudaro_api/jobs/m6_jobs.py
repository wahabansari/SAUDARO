"""Module 6 scheduled jobs and outbox e-mail handlers (docs/backend-module6.md section 7). Same rules as the earlier
modules: an advisory lock per job and every job is safe to run twice. Run as `python -m saudaro_api.jobs.chat_jobs <name>`.

    m6_cleanup_hourly   expired prefills (a day after they expired), unattached support files older than an hour
    m6_cleanup_daily    visitor markers, old search misses, old feedback and tickets
    m6_tariff_stale     tariff countries not checked for 150 days (an alert e-mail to staff, once a week)
    m6_fx_stale         newest exchange rates older than 3 days (an alert e-mail to staff, once a day)
    m6_content_verify   files on disk that differ from the last good content sync (an alert e-mail, once a day)

The two cleanup jobs need a storage client (the worker entry point passes it)."""

import html
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.config import Settings, get_settings
from saudaro_api.content_sync import verify
from saudaro_api.db.session import Database
from saudaro_api.email import Email, Mailer
from saudaro_api.jobs.order_jobs import _locked, _once
from saudaro_api.logging import get_logger
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m6 import (
    CalcPrefill,
    ContentFeedback,
    FeedbackSeen,
    FxHistory,
    HelpSearchMiss,
    SupportAttachment,
    SupportTicket,
    TariffCountry,
    ToolSeen,
)
from saudaro_api.security import FieldCrypto
from saudaro_api.storage import PRIVATE_BUCKET, Storage

log = get_logger(__name__)
PREFILL_KEEP = timedelta(days=1)
UNATTACHED_AFTER = timedelta(hours=1)
SEEN_KEEP = timedelta(days=2)
MISS_KEEP = timedelta(days=180)
RECORD_KEEP = timedelta(days=730)
TARIFF_STALE = timedelta(days=150)
FX_STALE = timedelta(days=3)
FILE_LINK_SECONDS = 7 * 86_400


async def _remove_files(session: AsyncSession, storage: Storage, rows: list[SupportAttachment]) -> None:
    if rows:
        await storage.delete(PRIVATE_BUCKET, [r.storage_key for r in rows])
        await session.execute(delete(SupportAttachment).where(SupportAttachment.id.in_([r.id for r in rows])))


async def cleanup_hourly(database: Database, storage: Storage, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "m6_cleanup_hourly"):
            return 0
        gone = await session.execute(delete(CalcPrefill).where(CalcPrefill.expires_at < now - PREFILL_KEEP))
        stale = list(
            (
                await session.execute(
                    select(SupportAttachment).where(
                        SupportAttachment.ticket_id.is_(None), SupportAttachment.created_at < now - UNATTACHED_AFTER
                    )
                )
            ).scalars()
        )
        await _remove_files(session, storage, stale)
        return int(gone.rowcount) + len(stale)  # type: ignore[attr-defined]


async def cleanup_daily(database: Database, storage: Storage, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    day = now.date()
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "m6_cleanup_daily"):
            return 0
        count = 0
        for stmt in (
            delete(ToolSeen).where(ToolSeen.day < day - SEEN_KEEP),
            delete(FeedbackSeen).where(FeedbackSeen.day < day - SEEN_KEEP),
            delete(HelpSearchMiss).where(HelpSearchMiss.last_seen < day - MISS_KEEP),
            delete(ContentFeedback).where(ContentFeedback.created_at < now - RECORD_KEEP),
        ):
            count += (await session.execute(stmt)).rowcount  # type: ignore[attr-defined]
        old = list(
            (
                await session.execute(select(SupportTicket.id).where(SupportTicket.created_at < now - RECORD_KEEP))
            ).scalars()
        )
        if old:
            files = list(
                (await session.execute(select(SupportAttachment).where(SupportAttachment.ticket_id.in_(old)))).scalars()
            )
            await _remove_files(session, storage, files)
            await session.execute(delete(SupportTicket).where(SupportTicket.id.in_(old)))
            count += len(old)
        return count


async def _alert(session: AsyncSession, kind: str, ref: str, text: str) -> bool:
    """One alert per (kind, ref), so a stale warning goes out once a day or a week and not on every run."""
    if not await _once(session, kind, str(uuid.uuid5(uuid.NAMESPACE_URL, f"{kind}:{ref}"))):
        return False
    session.add(Outbox(kind="m6.alert", payload={"text": text}))
    return True


async def tariff_stale(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "m6_tariff_stale"):
            return 0
        old = list(
            (
                await session.execute(
                    select(TariffCountry.country_code).where(
                        TariffCountry.active.is_(True), TariffCountry.checked_on < now.date() - TARIFF_STALE
                    )
                )
            ).scalars()
        )
        week = f"{now.isocalendar().year}-{now.isocalendar().week}"
        if old and await _alert(
            session, "m6_tariff_stale", week, f"Tariff rates not checked for 150 days: {', '.join(old)}"
        ):
            return len(old)
        return 0


async def fx_stale(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "m6_fx_stale"):
            return 0
        newest: date | None = (await session.execute(select(func.max(FxHistory.day)))).scalar()
        if newest is not None and now.date() - newest <= FX_STALE:
            return 0
        text = f"Exchange rates are older than 3 days (newest: {newest or 'none'})."
        return 1 if await _alert(session, "m6_fx_stale", now.date().isoformat(), text) else 0


async def content_verify(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    stale = await verify(database, Path(get_settings().content_dir))
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "m6_content_verify"):
            return 0
        text = f"Content files differ from the database: {', '.join(stale)}. Run content sync."
        if stale and await _alert(session, "m6_content_verify", now.date().isoformat(), text):
            return len(stale)
        return 0


JOBS: dict[str, Callable[[Database], Awaitable[Any]]] = {
    "m6_tariff_stale": tariff_stale,
    "m6_fx_stale": fx_stale,
    "m6_content_verify": content_verify,
}
STORAGE_JOBS: dict[str, Callable[[Database, Storage], Awaitable[Any]]] = {
    "m6_cleanup_hourly": cleanup_hourly,
    "m6_cleanup_daily": cleanup_daily,
}


# ------------------------------------------------------------------ outbox handlers
def _esc(value: str) -> str:
    return html.escape(value, quote=True)


def install_handlers(settings: Settings, mailer: Mailer, storage: Storage) -> None:
    """Registers the support and alert e-mail handlers. Called by the worker entry point and by tests."""
    from saudaro_api.jobs import chat_jobs

    crypto = FieldCrypto(settings.field_enc_keys.get_secret_value())
    inbox = settings.support_inbox_email

    async def ticket(session: AsyncSession, payload: dict[str, Any]) -> None:
        row = (
            await session.execute(select(SupportTicket).where(SupportTicket.id == payload["ticket_id"]))
        ).scalar_one_or_none()
        if row is None or row.email_sent_at is not None:
            return
        name = crypto.decrypt(row.name_enc, context="support:name")
        email = crypto.decrypt(row.email_enc, context="support:email")
        files = (
            (await session.execute(select(SupportAttachment).where(SupportAttachment.ticket_id == row.id)))
            .scalars()
            .all()
        )
        links = [
            (f.original_name, await storage.signed_url(PRIVATE_BUCKET, f.storage_key, FILE_LINK_SECONDS)) for f in files
        ]
        lines = [f"Ticket {row.ref} ({row.topic})", f"From: {name} <{email}>"]
        if row.linked_ref:
            lines.append(f"Linked: {row.linked_ref}" + (" (verified member)" if row.linked_id else " (not verified)"))
        if row.error_ref:
            lines.append(f"Error reference: {row.error_ref}")
        lines += ["", row.message, ""]
        lines += [f"File: {n} {u}" for n, u in links]
        if links:
            lines.append("Links work for 7 days.")
        body = "\n".join(lines)
        items = "".join(f'<li><a href="{_esc(u)}">{_esc(n)}</a></li>' for n, u in links)
        await mailer.send(
            Email(
                inbox,
                f"New support ticket {row.ref} ({row.topic})",
                body,
                f"<p>{_esc(body).replace(chr(10), '<br>')}</p>" + (f"<ul>{items}</ul>" if items else ""),
                headers={"Reply-To": email},
            )
        )
        row.email_sent_at = datetime.now(UTC)

    async def confirm(session: AsyncSession, payload: dict[str, Any]) -> None:
        row = (
            await session.execute(select(SupportTicket).where(SupportTicket.id == payload["ticket_id"]))
        ).scalar_one_or_none()
        if row is None:
            return
        email = crypto.decrypt(row.email_enc, context="support:email")
        text = f"We received your message. Your reference is {row.ref}. We will reply by email."
        await mailer.send(Email(email, f"We received your message {row.ref}", text, f"<p>{_esc(text)}</p>"))

    async def alert(session: AsyncSession, payload: dict[str, Any]) -> None:
        text = str(payload["text"])
        await mailer.send(Email(inbox, "SAUDARO staff alert", text, f"<p>{_esc(text)}</p>"))

    chat_jobs.HANDLERS["support.ticket"] = ticket
    chat_jobs.HANDLERS["support.confirm"] = confirm
    chat_jobs.HANDLERS["m6.alert"] = alert

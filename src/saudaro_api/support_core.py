"""Support tickets, attachments and page feedback for Module 6 (docs/backend-module6.md sections 4.4, 5.4 and 8).

Privacy rules kept here: name and email are encrypted, the address and the visitor are stored only as keyed hashes
(never the raw IP), and nothing that identifies a person is written to the log."""

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import ratelimit
from saudaro_api.errors import AppError
from saudaro_api.logging import get_logger
from saudaro_api.media import (
    DOCX,
    XLSX,
    detect_type,
    display_name,
    inspect_docx,
    inspect_pdf,
    inspect_xlsx,
    not_allowed,
    process_image,
    scan,
    sha256,
)
from saudaro_api.models import CompanyMember
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m6 import ContentFeedback, FeedbackSeen, SupportAttachment, SupportTicket
from saudaro_api.models_orders import Order
from saudaro_api.schemas_m6 import FeedbackIn, TicketIn
from saudaro_api.security import FieldCrypto, keyed_hash
from saudaro_api.storage import PRIVATE_BUCKET, Storage

log = get_logger(__name__)
SUPPORT_MIMES = {"application/pdf", "image/jpeg", "image/png", "image/webp", XLSX, DOCX}
TEXT_EXTENSIONS = {".txt": "text/plain", ".csv": "text/csv"}
EXTENSIONS = {
    "application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", XLSX: "xlsx", DOCX: "docx",
    "text/plain": "txt", "text/csv": "csv",
}  # fmt: skip
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 25 * 1024 * 1024
MAX_FILES = 5
UNATTACHED_MINUTES = 60
MIN_FORM_SECONDS = 3
LINK_DAYS = 7


@dataclass(frozen=True)
class Caller:
    """Who is calling, as keyed hashes only. `user_id` is set when the caller sent a valid sign in token."""

    ip_hash: bytes
    user_id: str | None


def hashed(secret: bytes, *parts: str) -> bytes:
    return bytes.fromhex(keyed_hash(secret, *parts))


def caller_for(secret: bytes, ip: str | None, user_id: str | None) -> Caller:
    return Caller(hashed(secret, "ip", ip or "unknown"), user_id)


def attachment_invalid(message: str = "This file cannot be attached.") -> AppError:
    return AppError(
        "ATTACHMENT_INVALID", message, 422, extra={"field_errors": [{"field": "attachment_ids", "message": message}]}
    )


# ------------------------------------------------------------------ files
def _text_file(data: bytes, filename: str | None) -> str:
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if filename and "." in filename else ""
    if suffix not in TEXT_EXTENSIONS:
        raise not_allowed()
    try:
        body = data.decode("utf-8")
    except UnicodeDecodeError:
        raise not_allowed() from None
    if any(ord(c) < 9 or 13 < ord(c) < 32 for c in body):
        raise not_allowed()
    scan(data)
    return TEXT_EXTENSIONS[suffix]


def check_support_file(data: bytes, filename: str | None) -> str:
    """By content, never by name. Text files (txt, csv) have no signature, so they must be clean UTF-8 text."""
    try:
        mime = detect_type(data, SUPPORT_MIMES)
    except AppError:
        return _text_file(data, filename)
    if mime == "application/pdf":
        inspect_pdf(data)
    elif mime == XLSX:
        inspect_xlsx(data)
    elif mime == DOCX:
        inspect_docx(data)
    else:
        process_image(data, sizes=(240,))
    scan(data)
    return mime


async def save_attachment(
    session: AsyncSession, storage: Storage, caller: Caller, data: bytes, filename: str | None
) -> dict[str, Any]:
    mime = check_support_file(data, filename)
    key = f"support/{uuid.uuid4()}.{EXTENSIONS[mime]}"
    await storage.put(PRIVATE_BUCKET, key, data, mime)
    expires = datetime.now(UTC) + timedelta(minutes=UNATTACHED_MINUTES)
    row = SupportAttachment(
        storage_key=key, original_name=display_name(filename) or "file", mime=mime, size_bytes=len(data), sha256=sha256(data),
        uploader_hash=caller.ip_hash, expires_at=expires,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    return {
        "id": row.id,
        "name": row.original_name,
        "mime": mime,
        "size": len(data),
        "expires_at": expires.isoformat(),
    }


async def claim_attachments(session: AsyncSession, caller: Caller, ids: list[str]) -> list[SupportAttachment]:
    if not ids:
        return []
    if len(set(ids)) != len(ids):
        raise attachment_invalid("The same file is listed twice.")
    try:
        rows = (
            (await session.execute(select(SupportAttachment).where(SupportAttachment.id.in_(ids)).with_for_update()))
            .scalars()
            .all()
        )
    except Exception:  # a malformed uuid is the same as an unknown file
        raise attachment_invalid() from None
    now = datetime.now(UTC)
    if len(rows) != len(ids) or any(
        r.ticket_id is not None
        or r.uploader_hash != caller.ip_hash
        or (r.expires_at is not None and r.expires_at <= now)
        for r in rows
    ):
        raise attachment_invalid()
    if len(rows) > MAX_FILES or sum(r.size_bytes for r in rows) > MAX_TOTAL_BYTES:
        raise AppError(
            "ATTACHMENT_LIMIT",
            "Attach up to 5 files, 25 MB in total.",
            422,
            extra={"field_errors": [{"field": "attachment_ids", "message": "Attach up to 5 files, 25 MB in total."}]},
        )
    return list(rows)


# ------------------------------------------------------------------ tickets
def fake_ref(now: datetime) -> str:
    return f"SUP-{now.year}-{secrets.randbelow(900_000) + 100_000}"


def too_fast(data: TicketIn, now: datetime) -> bool:
    """A filled hidden field, or a form posted less than 3 seconds after it was shown (or with no start time), is a bot."""
    if data.website:
        return True
    if data.form_started_at is None:
        return True
    return now.timestamp() * 1000 - data.form_started_at < MIN_FORM_SECONDS * 1000


async def _link(session: AsyncSession, user_id: str | None, linked_ref: str | None) -> tuple[str | None, str | None]:
    """Order and RFQ numbers are matched only when the signed in user belongs to that record's company."""
    if not linked_ref or not user_id:
        return None, None
    ref = linked_ref.strip().upper()
    companies = list(
        (
            await session.execute(
                select(CompanyMember.company_id).where(
                    CompanyMember.user_id == user_id, CompanyMember.status == "active"
                )
            )
        ).scalars()
    )
    if not companies:
        return None, None
    if ref.startswith("ORD-"):
        row = (
            await session.execute(
                select(Order.id).where(
                    Order.number == ref,
                    (Order.buyer_company_id.in_(companies)) | (Order.seller_company_id.in_(companies)),
                )
            )
        ).scalar_one_or_none()
        return ("order", row) if row else (None, None)
    if ref.startswith("RFQ-"):
        from saudaro_api.models_m3 import Rfq

        row = (
            await session.execute(select(Rfq.id).where(Rfq.number == ref, Rfq.buyer_company_id.in_(companies)))
        ).scalar_one_or_none()
        return ("rfq", row) if row else (None, None)
    return None, None


async def create_ticket(
    session: AsyncSession,
    crypto: FieldCrypto,
    secret: bytes,
    data: TicketIn,
    caller: Caller,
    idem_key: str | None,
    now: datetime,
) -> tuple[dict[str, Any], bool]:
    """Returns (answer, created). A repeated Idempotency-Key from the same caller returns the first answer."""
    idem = hashed(secret, "idem", caller.ip_hash.hex(), idem_key) if idem_key else None
    if idem is not None:
        found = (
            await session.execute(select(SupportTicket.ref).where(SupportTicket.idem_hash == idem))
        ).scalar_one_or_none()
        if found:
            return {"ref": found, "message": "We received your message."}, False
    files = await claim_attachments(session, caller, data.attachment_ids)
    kind, linked_id = await _link(session, caller.user_id, data.linked_ref)
    company_id = None
    if caller.user_id:
        company_id = (
            await session.execute(
                select(CompanyMember.company_id)
                .where(CompanyMember.user_id == caller.user_id, CompanyMember.status == "active")
                .limit(1)
            )
        ).scalar_one_or_none()
    number = (await session.execute(text("SELECT nextval('app.support_ref_seq')"))).scalar_one()
    ref = f"SUP-{now.year}-{int(number):06d}"
    email_hash = hashed(secret, "email", data.email)
    row = SupportTicket(
        ref=ref, user_id=caller.user_id, company_id=company_id, name_enc=crypto.encrypt(data.name, context="support:name"),
        email_enc=crypto.encrypt(data.email, context="support:email"), email_hash=email_hash, topic=data.topic,
        linked_kind=kind, linked_ref=data.linked_ref, linked_id=linked_id, error_ref=data.error_ref, message=data.message,
        ip_hash=caller.ip_hash, idem_hash=idem,
    )  # fmt: skip
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError:  # two posts with the same key at once: the second one gets the first answer
        found = (await session.execute(select(SupportTicket.ref).where(SupportTicket.idem_hash == idem))).scalar_one()
        return {"ref": found, "message": "We received your message."}, False
    for f in files:
        f.ticket_id = row.id
        f.expires_at = None
    session.add(Outbox(kind="support.ticket", payload={"ticket_id": row.id}))
    wait = await ratelimit.hit(session, ratelimit.TICKET_CONFIRM_EMAIL, email_hash.hex())
    if wait is None:  # a 4th confirmation to the same address in a day is skipped, the ticket itself still counts
        session.add(Outbox(kind="support.confirm", payload={"ticket_id": row.id}))
    log.info("support_ticket_created", topic=data.topic, files=len(files), signed_in=caller.user_id is not None)
    return {"ref": ref, "message": "We received your message."}, True


# ------------------------------------------------------------------ feedback
async def save_feedback(session: AsyncSession, secret: bytes, data: FeedbackIn, caller: Caller, today: date) -> bool:
    """One vote per visitor per page per day. A second vote the same day is accepted but changes nothing,
    except that a No may add its comment once (the page asks for it after the vote is saved)."""
    visitor = hashed(secret, "visitor", today.isoformat(), data.page_key, caller.ip_hash.hex(), caller.user_id or "")
    seen = await session.execute(
        pg_insert(FeedbackSeen).values(day=today, page_key=data.page_key, visitor_hash=visitor).on_conflict_do_nothing()
    )
    if not seen.rowcount:  # type: ignore[attr-defined]
        if data.vote == "no" and data.comment:
            await session.execute(
                update(ContentFeedback)
                .where(
                    ContentFeedback.page_key == data.page_key,
                    ContentFeedback.visitor_hash == visitor,
                    ContentFeedback.day == today,
                    ContentFeedback.vote == "no",
                    ContentFeedback.comment.is_(None),
                )
                .values(comment=data.comment)
            )
        return False
    session.add(
        ContentFeedback(
            page_key=data.page_key,
            vote=data.vote,
            comment=data.comment,
            user_id=caller.user_id,
            visitor_hash=visitor,
            day=today,
        )
    )
    return True


async def ticket_count(session: AsyncSession) -> int:
    return int((await session.execute(select(func.count()).select_from(SupportTicket))).scalar_one())

"""Module 3 tables, parts 2 and 3: threads, offers, deals, samples, notifications
(mirrors migrations/versions/0005_threads_offers.py and 0006_samples_notifications.py)."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, LargeBinary, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=_NOW)


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


class Thread(_AppTable):
    __tablename__ = "threads"
    id: Mapped[str] = _id()
    kind: Mapped[str] = mapped_column(Text)
    rfq_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.rfqs.id"))
    quotation_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.quotations.id"))
    product_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.products.id"))
    buyer_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    seller_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    status: Mapped[str] = mapped_column(Text, server_default="open")
    last_message_id: Mapped[int | None] = mapped_column(BigInteger)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deal_id: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class ThreadMember(_AppTable):
    __tablename__ = "thread_members"
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    last_read_message_id: Mapped[int] = mapped_column(BigInteger, server_default="0")
    emailed_message_id: Mapped[int] = mapped_column(BigInteger, server_default="0")
    muted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(_AppTable):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ref: Mapped[str] = mapped_column(UUID, server_default=text("gen_random_uuid()"))
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    sender_user_id: Mapped[str | None] = mapped_column(UUID)
    sender_company_id: Mapped[str | None] = mapped_column(UUID)
    client_id: Mapped[str | None] = mapped_column(UUID)
    type: Mapped[str] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    original_body: Mapped[str | None] = mapped_column(Text)
    offer_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.offers.id"))
    attachment_id: Mapped[str | None] = mapped_column(UUID)
    sample_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.sample_requests.id"))
    masked: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _ts()
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ThreadAttachment(_AppTable):
    __tablename__ = "thread_attachments"
    id: Mapped[str] = _id()
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    uploader_user_id: Mapped[str] = mapped_column(UUID)
    file_path: Mapped[str] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class ThreadEvent(_AppTable):
    __tablename__ = "thread_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    kind: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = _ts()


class Block(_AppTable):
    __tablename__ = "blocks"
    blocker_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    blocked_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    created_at: Mapped[datetime] = _ts()


class Offer(_AppTable):
    __tablename__ = "offers"
    id: Mapped[str] = _id()
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    from_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    created_by: Mapped[str] = mapped_column(UUID)
    parent_offer_id: Mapped[str | None] = mapped_column(UUID)
    quotation_id: Mapped[str | None] = mapped_column(UUID)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    qty: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit: Mapped[str] = mapped_column(Text)
    incoterm: Mapped[str] = mapped_column(Text)
    port: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class Deal(_AppTable):
    __tablename__ = "deals"
    id: Mapped[str] = _id()
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    rfq_id: Mapped[str | None] = mapped_column(UUID)
    quotation_id: Mapped[str | None] = mapped_column(UUID)
    offer_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.offers.id"))
    buyer_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    seller_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    product_title: Mapped[str | None] = mapped_column(Text)
    qty: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    incoterm: Mapped[str] = mapped_column(Text)
    port: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    agreed_at: Mapped[datetime] = _ts()
    status: Mapped[str] = mapped_column(Text, server_default="agreed")


class IdempotencyKey(_AppTable):
    __tablename__ = "idempotency_keys"
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    key: Mapped[str] = mapped_column(UUID, primary_key=True)
    route: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int] = mapped_column(Integer)
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _ts()


class Outbox(_AppTable):
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _ts()
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dead_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SampleRequest(_AppTable):
    __tablename__ = "sample_requests"
    id: Mapped[str] = _id()
    thread_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.threads.id"))
    product_id: Mapped[str | None] = mapped_column(UUID)
    buyer_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    seller_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    created_by: Mapped[str] = mapped_column(UUID)
    type: Mapped[str] = mapped_column(Text)
    qty: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit: Mapped[str] = mapped_column(Text)
    test_purpose: Mapped[str | None] = mapped_column(Text)
    courier_mode: Mapped[str] = mapped_column(Text)
    fee_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    fee_currency: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="requested")
    decline_reason: Mapped[str | None] = mapped_column(Text)
    courier: Mapped[str | None] = mapped_column(Text)
    tracking_no: Mapped[str | None] = mapped_column(Text)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class SampleDelivery(_AppTable):
    __tablename__ = "sample_delivery"
    sample_request_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.sample_requests.id"), primary_key=True)
    company_name: Mapped[str | None] = mapped_column(Text)
    contact_name: Mapped[str | None] = mapped_column(Text)
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    address_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    city: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)


class Notification(_AppTable):
    __tablename__ = "notifications"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    company_id: Mapped[str | None] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    body_short: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class EmailOutbox(_AppTable):
    __tablename__ = "email_outbox"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    template: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    send_after: Mapped[datetime] = _ts()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class ReminderSent(_AppTable):
    __tablename__ = "reminders_sent"
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    ref: Mapped[str] = mapped_column(UUID, primary_key=True)
    sent_at: Mapped[datetime] = _ts()

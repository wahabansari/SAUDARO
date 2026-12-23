"""Module 3 tables, part 1: RFQs and quotations (mirrors migrations/versions/0004_rfq_quotes.py)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    FetchedValue,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=_NOW)


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


class Rfq(_AppTable):
    __tablename__ = "rfqs"
    id: Mapped[str] = _id()
    # Set only by the publish/close paths with column-level UPDATE grants; never part of an INSERT.
    number: Mapped[str | None] = mapped_column(Text, server_default=FetchedValue())
    buyer_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    created_by: Mapped[str] = mapped_column(UUID)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    product_name: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.categories.id"))
    hs_code: Mapped[str | None] = mapped_column(Text)
    specs: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(15, 3))
    unit: Mapped[str | None] = mapped_column(Text)
    target_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    target_currency: Mapped[str | None] = mapped_column(Text)
    target_visible: Mapped[bool] = mapped_column(Boolean, server_default="false")
    quotes_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_by: Mapped[date | None] = mapped_column(Date)
    sample_pref: Mapped[str] = mapped_column(Text, server_default="none")
    incoterm: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    dest_country: Mapped[str | None] = mapped_column(Text)
    dest_port: Mapped[str | None] = mapped_column(Text)
    packaging: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    visibility: Mapped[str] = mapped_column(Text, server_default="verified")
    link_hash: Mapped[str | None] = mapped_column(Text)
    required_cert_ids: Mapped[list[str]] = mapped_column(ARRAY(UUID), server_default="{}")
    supplier_country: Mapped[str | None] = mapped_column(Text)
    min_supplier_years: Mapped[int | None] = mapped_column(SmallInteger)
    billing_name: Mapped[str | None] = mapped_column(Text)
    tax_no_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    billing_address: Mapped[str | None] = mapped_column(Text)
    invoice_currency: Mapped[str | None] = mapped_column(Text)
    invoice_prefs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    awarded_quote_id: Mapped[str | None] = mapped_column(UUID, server_default=FetchedValue())
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class RfqAttachment(_AppTable):
    __tablename__ = "rfq_attachments"
    id: Mapped[str] = _id()
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"))
    file_path: Mapped[str] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class RfqInvite(_AppTable):
    __tablename__ = "rfq_invites"
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"), primary_key=True)
    store_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    invited_by: Mapped[str] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()


class RfqMatch(_AppTable):
    __tablename__ = "rfq_matches"
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"), primary_key=True)
    store_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    score: Mapped[Decimal] = mapped_column(Numeric(6, 2), server_default="0")
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RfqQuestion(_AppTable):
    __tablename__ = "rfq_questions"
    id: Mapped[str] = _id()
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"))
    store_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    answered_by: Mapped[str | None] = mapped_column(UUID)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _ts()


class RfqEvent(_AppTable):
    __tablename__ = "rfq_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"))
    kind: Mapped[str] = mapped_column(Text)
    actor_company_id: Mapped[str | None] = mapped_column(UUID)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = _ts()


class Quotation(_AppTable):
    __tablename__ = "quotations"
    id: Mapped[str] = _id()
    rfq_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.rfqs.id"))
    seller_company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    created_by: Mapped[str] = mapped_column(UUID)
    product_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.products.id"))
    status: Mapped[str] = mapped_column(Text, server_default="sent")
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    qty_available: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit: Mapped[str] = mapped_column(Text)
    incoterm: Mapped[str] = mapped_column(Text)
    port: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    moq: Mapped[Decimal | None] = mapped_column(Numeric(15, 3))
    sample_policy: Mapped[str] = mapped_column(Text, server_default="none")
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class QuotationVersion(_AppTable):
    __tablename__ = "quotation_versions"
    quotation_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.quotations.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    qty_available: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    payment_terms: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_at: Mapped[datetime] = _ts()

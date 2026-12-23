"""Module 5 tables (mirrors migrations/versions/0008_invoicing_growth.py)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Integer, LargeBinary, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=_NOW)


def _when() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


class Invoice(_AppTable):
    __tablename__ = "invoices"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    client_company_id: Mapped[str] = mapped_column(UUID)
    order_id: Mapped[str | None] = mapped_column(UUID)
    quote_id: Mapped[str | None] = mapped_column(UUID)
    doc_type: Mapped[str] = mapped_column(Text)
    number: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    currency: Mapped[str] = mapped_column(Text)
    issue_date: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    incoterm: Mapped[str | None] = mapped_column(Text)
    incoterm_place: Mapped[str | None] = mapped_column(Text)
    payment_terms_code: Mapped[str | None] = mapped_column(Text)
    port_of_loading: Mapped[str | None] = mapped_column(Text)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    bill_to_name: Mapped[str] = mapped_column(Text)
    bill_to_address: Mapped[str] = mapped_column(Text)
    bill_to_tax_no_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    freight: Mapped[Decimal] = mapped_column(Numeric(20, 4), server_default="0")
    insurance: Mapped[Decimal] = mapped_column(Numeric(20, 4), server_default="0")
    discount: Mapped[Decimal] = mapped_column(Numeric(20, 4), server_default="0")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(20, 4), server_default="0")
    total: Mapped[Decimal] = mapped_column(Numeric(20, 4), server_default="0")
    total_words: Mapped[str | None] = mapped_column(Text)
    terms_text: Mapped[str | None] = mapped_column(Text)
    message_text: Mapped[str | None] = mapped_column(Text)
    template: Mapped[str] = mapped_column(Text, server_default="classic")
    accent_color: Mapped[str | None] = mapped_column(Text)
    show_qr: Mapped[bool] = mapped_column(Boolean, server_default="true")
    show_signature: Mapped[bool] = mapped_column(Boolean, server_default="false")
    signatory_name: Mapped[str | None] = mapped_column(Text)
    parent_invoice_id: Mapped[str | None] = mapped_column(UUID)
    credit_reason: Mapped[str | None] = mapped_column(Text)
    total_differs_reason: Mapped[str | None] = mapped_column(Text)
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pdf_path: Mapped[str | None] = mapped_column(Text)
    pdf_sha256: Mapped[str | None] = mapped_column(Text)
    verify_token_hash: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = _when()
    first_viewed_at: Mapped[datetime | None] = _when()
    accepted_at: Mapped[datetime | None] = _when()
    accepted_by: Mapped[str | None] = mapped_column(UUID)
    paid_at: Mapped[datetime | None] = _when()
    paid_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 4))
    paid_note: Mapped[str | None] = mapped_column(Text)
    void_at: Mapped[datetime | None] = _when()
    void_reason: Mapped[str | None] = mapped_column(Text)
    remind_before_days: Mapped[int | None] = mapped_column(Integer)
    resend_count: Mapped[int] = mapped_column(Integer, server_default="0")
    last_resend_day: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    created_by: Mapped[str] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class InvoiceItem(_AppTable):
    __tablename__ = "invoice_items"
    invoice_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    hs_code: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 4))
    unit: Mapped[str] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 4))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 4))


class InvoiceRecipient(_AppTable):
    __tablename__ = "invoice_recipients"
    id: Mapped[str] = _id()
    invoice_id: Mapped[str] = mapped_column(UUID)
    user_id: Mapped[str | None] = mapped_column(UUID)
    email: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    delivered_at: Mapped[datetime | None] = _when()
    bounced_at: Mapped[datetime | None] = _when()


class InvoiceEvent(_AppTable):
    __tablename__ = "invoice_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    actor_user_id: Mapped[str | None] = mapped_column(UUID)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    at: Mapped[datetime] = _ts()


class InvoiceSequence(_AppTable):
    __tablename__ = "invoice_sequences"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    doc_type: Mapped[str] = mapped_column(Text, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_no: Mapped[int] = mapped_column(Integer, server_default="0")


class InvoiceSettings(_AppTable):
    __tablename__ = "company_invoice_settings"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    default_template: Mapped[str] = mapped_column(Text, server_default="classic")
    accent_color: Mapped[str | None] = mapped_column(Text)
    default_terms: Mapped[str | None] = mapped_column(Text)
    default_message: Mapped[str | None] = mapped_column(Text)
    default_due_days: Mapped[int] = mapped_column(Integer, server_default="30")
    signatory_name: Mapped[str | None] = mapped_column(Text)
    signatory_title: Mapped[str | None] = mapped_column(Text)
    footer_text: Mapped[str | None] = mapped_column(Text)
    show_qr: Mapped[bool] = mapped_column(Boolean, server_default="true")
    show_signature: Mapped[bool] = mapped_column(Boolean, server_default="false")
    updated_at: Mapped[datetime] = _ts()


class BrandAsset(_AppTable):
    __tablename__ = "brand_assets"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    storage_path: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    bytes: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = _ts()


class InvoiceReminder(_AppTable):
    __tablename__ = "invoice_reminders"
    invoice_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    sent_at: Mapped[datetime | None] = _when()


class Plan(_AppTable):
    __tablename__ = "plans"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    price_usd_month: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    limits: Mapped[dict[str, Any]] = mapped_column(JSONB)
    features: Mapped[dict[str, Any]] = mapped_column(JSONB)
    search_boost: Mapped[int] = mapped_column(Integer, server_default="0")
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class PlanGrant(_AppTable):
    __tablename__ = "plan_grants"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    plan_code: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = _ts()
    ends_at: Mapped[datetime | None] = _when()
    reference: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()


class PlanRequest(_AppTable):
    __tablename__ = "plan_requests"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    plan_code: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="requested")
    requested_by: Mapped[str] = mapped_column(UUID)
    contact_note: Mapped[str | None] = mapped_column(Text)
    staff_note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(UUID)
    decided_at: Mapped[datetime | None] = _when()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class UsageCounter(_AppTable):
    __tablename__ = "usage_counters"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    period_start: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, server_default="0")


class PlanEvent(_AppTable):
    __tablename__ = "plan_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    at: Mapped[datetime] = _ts()


class ImportJob(_AppTable):
    __tablename__ = "import_jobs"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    created_by: Mapped[str] = mapped_column(UUID)
    status: Mapped[str] = mapped_column(Text, server_default="uploaded")
    original_name: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    file_sha256: Mapped[str | None] = mapped_column(Text)
    total_rows: Mapped[int] = mapped_column(Integer, server_default="0")
    ok_rows: Mapped[int] = mapped_column(Integer, server_default="0")
    error_rows: Mapped[int] = mapped_column(Integer, server_default="0")
    published_rows: Mapped[int] = mapped_column(Integer, server_default="0")
    fail_reason: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = _when()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class ImportRow(_AppTable):
    __tablename__ = "import_rows"
    job_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    row_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    parsed: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    status: Mapped[str] = mapped_column(Text, server_default="ok")
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    hs_suggestion: Mapped[str | None] = mapped_column(Text)
    product_id: Mapped[str | None] = mapped_column(UUID)


class ReferralCode(_AppTable):
    __tablename__ = "referral_codes"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    code: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class Referral(_AppTable):
    """One invited address or one company that joined with a code (table `referral_invitations`)."""

    __tablename__ = "referral_invitations"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    created_by: Mapped[str] = mapped_column(UUID)
    channel: Mapped[str] = mapped_column(Text)
    email_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    email_hash: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="invited")
    invited_company_id: Mapped[str | None] = mapped_column(UUID)
    counted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    sent_at: Mapped[datetime | None] = _when()
    joined_at: Mapped[datetime | None] = _when()
    verified_at: Mapped[datetime | None] = _when()
    first_deal_at: Mapped[datetime | None] = _when()
    reminder_count: Mapped[int] = mapped_column(Integer, server_default="0")
    last_reminder_at: Mapped[datetime | None] = _when()
    created_at: Mapped[datetime] = _ts()


class ReferralReward(_AppTable):
    __tablename__ = "referral_rewards"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    milestone: Mapped[int] = mapped_column(Integer)
    reward_type: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="earned")
    grant_id: Mapped[str | None] = mapped_column(UUID)
    earned_at: Mapped[datetime] = _ts()


class EmailSuppression(_AppTable):
    __tablename__ = "email_suppressions"
    email_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = _ts()


class HistoryClaim(_AppTable):
    __tablename__ = "history_claims"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID)
    counterparty_name: Mapped[str] = mapped_column(Text)
    counterparty_country: Mapped[str] = mapped_column(Text)
    counterparty_email_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    goods_summary: Mapped[str] = mapped_column(Text)
    year: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="submitted")
    confirm_token_hash: Mapped[str | None] = mapped_column(Text)
    confirm_expires_at: Mapped[datetime | None] = _when()
    counterparty_answer: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(UUID)
    reviewed_at: Mapped[datetime | None] = _when()
    reject_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class HistoryFile(_AppTable):
    __tablename__ = "history_files"
    id: Mapped[str] = _id()
    claim_id: Mapped[str] = mapped_column(UUID)
    storage_path: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class StoreShareSettings(_AppTable):
    __tablename__ = "store_share_settings"
    store_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    share_title: Mapped[str | None] = mapped_column(Text)
    share_text: Mapped[str | None] = mapped_column(Text)
    button_text: Mapped[str | None] = mapped_column(Text)
    button_color: Mapped[str] = mapped_column(Text, server_default="brand")
    updated_at: Mapped[datetime] = _ts()


class StoreVisitDaily(_AppTable):
    __tablename__ = "store_visit_daily"
    store_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    views: Mapped[int] = mapped_column(Integer, server_default="0")


class VisitSeen(_AppTable):
    __tablename__ = "visit_seen"
    day_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    store_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)

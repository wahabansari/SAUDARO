"""Module 2 tables (mirrors migrations/versions/0003_marketplace.py). The public views are read as plain tables."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _ts(**kw: Any) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=_NOW, **kw)


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


class Category(_AppTable):
    __tablename__ = "categories"
    id: Mapped[str] = _id()
    parent_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.categories.id"))
    slug: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class CertificationType(_AppTable):
    __tablename__ = "certification_types"
    id: Mapped[str] = _id()
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)


class StoreProfile(_AppTable):
    __tablename__ = "store_profiles"
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    slug: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    about: Mapped[str | None] = mapped_column(Text)
    cover_path: Mapped[str | None] = mapped_column(Text)
    logo_path: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text)
    main_products: Mapped[str | None] = mapped_column(Text)
    export_markets: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    year_established: Mapped[int | None] = mapped_column(SmallInteger)
    employees_band: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class Product(_AppTable):
    __tablename__ = "products"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    category_id: Mapped[str | None] = mapped_column(UUID, ForeignKey("app.categories.id"))
    slug: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    moq_qty: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    moq_unit: Mapped[str | None] = mapped_column(Text)
    incoterms: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    loading_port: Mapped[str | None] = mapped_column(Text)
    hs_code: Mapped[str | None] = mapped_column(Text)
    lead_time_min_days: Mapped[int | None] = mapped_column(SmallInteger)
    lead_time_max_days: Mapped[int | None] = mapped_column(SmallInteger)
    packing_text: Mapped[str | None] = mapped_column(Text)
    price_currency: Mapped[str] = mapped_column(Text, server_default="USD")
    price_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    price_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    price_negotiable: Mapped[bool] = mapped_column(Boolean, server_default="false")
    price_on_request: Mapped[bool] = mapped_column(Boolean, server_default="false")
    samples_available: Mapped[bool] = mapped_column(Boolean, server_default="false")
    accepts_lc: Mapped[bool] = mapped_column(Boolean, server_default="false")
    origin_country: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    import_job_id: Mapped[str | None] = mapped_column(UUID)
    paused_by_plan: Mapped[bool] = mapped_column(Boolean, server_default="false")
    view_count: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class PriceTier(_AppTable):
    __tablename__ = "product_price_tiers"
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"), primary_key=True)
    min_qty: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    max_qty: Mapped[int | None] = mapped_column(BigInteger)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class ProductSpec(_AppTable):
    __tablename__ = "product_specs"
    id: Mapped[str] = _id()
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"))
    label: Mapped[str] = mapped_column(Text)
    value: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")


class ProductImage(_AppTable):
    __tablename__ = "product_images"
    id: Mapped[str] = _id()
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"))
    storage_path: Mapped[str] = mapped_column(Text)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    alt_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class ProductCertification(_AppTable):
    __tablename__ = "product_certifications"
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"), primary_key=True)
    certification_type_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.certification_types.id"), primary_key=True)


class ProductFaq(_AppTable):
    __tablename__ = "product_faqs"
    id: Mapped[str] = _id()
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = _ts()


class ProductDocument(_AppTable):
    __tablename__ = "product_documents"
    id: Mapped[str] = _id()
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"))
    kind: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    access: Mapped[str] = mapped_column(Text)
    valid_to: Mapped[date | None] = mapped_column(Date)
    checked_by_staff: Mapped[bool] = mapped_column(Boolean, server_default="false")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class ProductHistory(_AppTable):
    __tablename__ = "product_history"
    id: Mapped[str] = _id()
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"))
    changed_by: Mapped[str | None] = mapped_column(UUID)
    field: Mapped[str] = mapped_column(Text)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class StoreCertificate(_AppTable):
    __tablename__ = "store_certificates"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    certification_type_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.certification_types.id"))
    number: Mapped[str] = mapped_column(Text)
    issuer: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)
    file_path: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class VerificationApplication(_AppTable):
    __tablename__ = "verification_applications"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    target_level: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    prepared_by: Mapped[str] = mapped_column(UUID)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(UUID)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    high_risk: Mapped[bool] = mapped_column(Boolean, server_default="false")
    first_approved_by: Mapped[str | None] = mapped_column(UUID)
    decision_note: Mapped[str | None] = mapped_column(Text)
    next_check_at: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()


class VerificationDocument(_AppTable):
    __tablename__ = "verification_documents"
    id: Mapped[str] = _id()
    application_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.verification_applications.id"))
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    kind: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(Text)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="uploaded")
    reject_reason: Mapped[str | None] = mapped_column(Text)
    reject_note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(UUID)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class VerificationEvent(_AppTable):
    __tablename__ = "verification_events"
    id: Mapped[str] = _id()
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"))
    application_id: Mapped[str | None] = mapped_column(UUID)
    level_from: Mapped[int] = mapped_column(SmallInteger)
    level_to: Mapped[int] = mapped_column(SmallInteger)
    reason: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()


class StoreStats(_AppTable):
    __tablename__ = "store_stats"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    window_end: Mapped[date] = mapped_column(Date)
    deals_completed: Mapped[int | None] = mapped_column(Integer)
    on_time_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    response_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    dispute_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    repeat_buyer_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    avg_reply_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    rating_avg: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int | None] = mapped_column(Integer)
    export_markets_count: Mapped[int | None] = mapped_column(Integer)


class DealRecord(_AppTable):
    __tablename__ = "deal_records"
    id: Mapped[str] = _id()
    seller_company_id: Mapped[str] = mapped_column(UUID)
    buyer_country: Mapped[str] = mapped_column(Text)
    buyer_label: Mapped[str] = mapped_column(Text)
    product_title: Mapped[str] = mapped_column(Text)
    value_band: Mapped[str] = mapped_column(Text)
    delivery_result: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    days_late: Mapped[int | None] = mapped_column(Integer)


class Review(_AppTable):
    __tablename__ = "reviews"
    id: Mapped[str] = _id()
    deal_record_id: Mapped[str] = mapped_column(UUID)
    seller_company_id: Mapped[str] = mapped_column(UUID)
    product_id: Mapped[str | None] = mapped_column(UUID)
    reviewer_company_id: Mapped[str | None] = mapped_column(UUID)
    reviewer_label: Mapped[str | None] = mapped_column(Text)
    rating_overall: Mapped[int] = mapped_column(SmallInteger)
    rating_quality: Mapped[int | None] = mapped_column(SmallInteger)
    rating_as_described: Mapped[int | None] = mapped_column(SmallInteger)
    rating_communication: Mapped[int | None] = mapped_column(SmallInteger)
    rating_shipping: Mapped[int | None] = mapped_column(SmallInteger)
    body: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    would_order_again: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="visible")
    created_at: Mapped[datetime] = _ts()


class SavedStore(_AppTable):
    __tablename__ = "saved_stores"
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    created_at: Mapped[datetime] = _ts()


class SavedProduct(_AppTable):
    __tablename__ = "saved_products"
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    product_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.products.id"), primary_key=True)
    created_at: Mapped[datetime] = _ts()


class CompareSet(_AppTable):
    __tablename__ = "compare_sets"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    created_at: Mapped[datetime] = _ts()


class CompareItem(_AppTable):
    __tablename__ = "compare_items"
    compare_set_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.compare_sets.id"), primary_key=True)
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id"), primary_key=True)
    product_id: Mapped[str | None] = mapped_column(UUID)
    position: Mapped[int] = mapped_column(SmallInteger)


class Report(_AppTable):
    __tablename__ = "reports"
    id: Mapped[str] = _id()
    reporter_id: Mapped[str] = mapped_column(UUID)
    target_type: Mapped[str] = mapped_column(Text)
    target_id: Mapped[str] = mapped_column(UUID)
    reason: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    resolved_by: Mapped[str | None] = mapped_column(UUID)
    resolved_note: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class StoreDailyStat(_AppTable):
    __tablename__ = "store_daily_stats"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    views: Mapped[int] = mapped_column(Integer, server_default="0")
    saves: Mapped[int] = mapped_column(Integer, server_default="0")
    compare_adds: Mapped[int] = mapped_column(Integer, server_default="0")


class ExpiryReminder(_AppTable):
    __tablename__ = "expiry_reminders"
    subject_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    days_before: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    expiry_date: Mapped[date] = mapped_column(Date, primary_key=True)
    sent_at: Mapped[datetime] = _ts()


# ---- the public views, read as tables. Every public query goes through these, never the base tables. ----
_views = MetaData()
PublicProduct = Table(
    "v_public_products",
    _views,
    Column("id", UUID),
    Column("slug", Text),
    Column("title", Text),
    Column("summary", Text),
    Column("category_id", UUID),
    Column("category_slug", Text),
    Column("category_name", Text),
    Column("category_parent_id", UUID),
    Column("company_id", UUID),
    Column("store_slug", Text),
    Column("store_name", Text),
    Column("store_country", Text),
    Column("store_level", SmallInteger),
    Column("supplier_type", Text),
    Column("store_since", DateTime(timezone=True)),
    Column("moq_qty", Numeric(14, 2)),
    Column("moq_unit", Text),
    Column("incoterms", ARRAY(Text)),
    Column("loading_port", Text),
    Column("hs_code", Text),
    Column("lead_time_min_days", SmallInteger),
    Column("lead_time_max_days", SmallInteger),
    Column("price_currency", Text),
    Column("price_min", Numeric(14, 2)),
    Column("price_max", Numeric(14, 2)),
    Column("price_negotiable", Boolean),
    Column("price_on_request", Boolean),
    Column("samples_available", Boolean),
    Column("accepts_lc", Boolean),
    Column("origin_country", Text),
    Column("search_vector", TSVECTOR),
    Column("published_at", DateTime(timezone=True)),
    Column("view_count", Integer),
    Column("image_path", Text),
    schema="app",
)
PublicStore = Table(
    "v_public_stores",
    _views,
    Column("company_id", UUID),
    Column("slug", Text),
    Column("display_name", Text),
    Column("city", Text),
    Column("country", Text),
    Column("main_products", Text),
    Column("about", Text),
    Column("logo_path", Text),
    Column("cover_path", Text),
    Column("export_markets", ARRAY(Text)),
    Column("year_established", SmallInteger),
    Column("employees_band", Text),
    Column("published_at", DateTime(timezone=True)),
    Column("level", SmallInteger),
    Column("verified_until", Date),
    Column("supplier_type", Text),
    Column("member_since", DateTime(timezone=True)),
    Column("product_count", BigInteger),
    schema="app",
)

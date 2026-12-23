"""Module 6 tables (mirrors migrations/versions/0009_tools_guides_help.py). The generated `search` columns are
left out of the models on purpose: they are read only inside SQL expressions."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=_NOW)


class SiteSetting(_AppTable):
    __tablename__ = "site_settings"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = _ts()


class FxHistory(_AppTable):
    __tablename__ = "fx_history"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    currency: Mapped[str] = mapped_column(Text, primary_key=True)
    per_usd: Mapped[Decimal] = mapped_column(Numeric(20, 10))
    source: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = _ts()


class UserConsent(_AppTable):
    __tablename__ = "user_consents"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    version: Mapped[int] = mapped_column(Integer)
    choice: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()


class Incoterm(_AppTable):
    __tablename__ = "incoterms"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    edition: Mapped[str] = mapped_column(Text)
    group_letter: Mapped[str] = mapped_column(Text)
    sea_only: Mapped[bool] = mapped_column(Boolean, server_default="false")
    summary: Mapped[str] = mapped_column(Text)
    good_for: Mapped[str] = mapped_column(Text)
    risk_passes: Mapped[str] = mapped_column(Text)
    stages: Mapped[Any] = mapped_column(JSONB)
    calc_rule: Mapped[dict[str, Any]] = mapped_column(JSONB)
    sort: Mapped[int] = mapped_column(Integer)


class HsGroup(_AppTable):
    __tablename__ = "hs_groups"
    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    chapters: Mapped[list[str]] = mapped_column(ARRAY(Text))
    sort: Mapped[int] = mapped_column(Integer)


class HsParent(_AppTable):
    __tablename__ = "hs_parents"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    level: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)


class HsCode(_AppTable):
    __tablename__ = "hs_codes"
    code6: Mapped[str] = mapped_column(Text, primary_key=True)
    chapter: Mapped[str] = mapped_column(Text)
    heading: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    plain_words: Mapped[str | None] = mapped_column(Text)
    examples: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    group_slug: Mapped[str | None] = mapped_column(Text)
    edition: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)


class HsAlias(_AppTable):
    __tablename__ = "hs_aliases"
    id: Mapped[str] = _id()
    term: Mapped[str] = mapped_column(Text)
    code6: Mapped[str] = mapped_column(Text)
    weight: Mapped[int] = mapped_column(SmallInteger, server_default="1")


class HsNote(_AppTable):
    __tablename__ = "hs_notes"
    id: Mapped[str] = _id()
    scope_code: Mapped[str] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(Integer, server_default="0")


class TariffCountry(_AppTable):
    __tablename__ = "tariff_countries"
    country_code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(Text)
    valuation_basis: Mapped[str] = mapped_column(Text)
    tax_label: Mapped[str] = mapped_column(Text)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3))
    tax_base: Mapped[str] = mapped_column(Text, server_default="customs_plus_duty")
    checked_on: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class TariffRate(_AppTable):
    __tablename__ = "tariff_rates"
    country_code: Mapped[str] = mapped_column(Text, primary_key=True)
    code6: Mapped[str] = mapped_column(Text, primary_key=True)
    duty_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3))
    rate_note: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    checked_on: Mapped[date] = mapped_column(Date)


class Port(_AppTable):
    __tablename__ = "ports"
    unlocode: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    country_code: Mapped[str] = mapped_column(Text)
    is_sea: Mapped[bool] = mapped_column(Boolean, server_default="true")
    is_air: Mapped[bool] = mapped_column(Boolean, server_default="false")


class ContainerType(_AppTable):
    __tablename__ = "container_types"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    payload_t: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    inside_length_m: Mapped[Decimal] = mapped_column(Numeric(4, 1))


class Unit(_AppTable):
    __tablename__ = "units"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    to_tonne: Mapped[Decimal | None] = mapped_column(Numeric(20, 10))


class GlossaryTerm(_AppTable):
    __tablename__ = "glossary_terms"
    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    term: Mapped[str] = mapped_column(Text)
    definition: Mapped[str] = mapped_column(Text)
    letter: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    related: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    status: Mapped[str] = mapped_column(Text, server_default="published")
    content_hash: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = _ts()


class FaqItem(_AppTable):
    __tablename__ = "faq_items"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    topic: Mapped[str] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(Integer, server_default="0")
    status: Mapped[str] = mapped_column(Text, server_default="published")
    content_hash: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = _ts()


class HelpTopic(_AppTable):
    __tablename__ = "help_topics"
    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    blurb: Mapped[str] = mapped_column(Text)
    sort: Mapped[int] = mapped_column(Integer, server_default="0")
    audience: Mapped[str] = mapped_column(Text, server_default="both")


class HelpArticle(_AppTable):
    __tablename__ = "help_articles"
    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    topic_slug: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    blocks: Mapped[Any] = mapped_column(JSONB)
    audience: Mapped[str] = mapped_column(Text, server_default="both")
    related: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    sort: Mapped[int] = mapped_column(Integer, server_default="0")
    status: Mapped[str] = mapped_column(Text, server_default="published")
    reviewed_on: Mapped[date | None] = mapped_column(Date)
    content_hash: Mapped[str] = mapped_column(Text)
    body_text: Mapped[str] = mapped_column(Text, server_default="")
    updated_at: Mapped[datetime] = _ts()


class HelpSearchMiss(_AppTable):
    __tablename__ = "help_search_misses"
    norm_query: Mapped[str] = mapped_column(Text, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, server_default="1")
    last_seen: Mapped[date] = mapped_column(Date, server_default=text("current_date"))


class ContentSyncRun(_AppTable):
    __tablename__ = "content_sync_runs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = _ts()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added: Mapped[int] = mapped_column(Integer, server_default="0")
    changed: Mapped[int] = mapped_column(Integer, server_default="0")
    removed: Mapped[int] = mapped_column(Integer, server_default="0")
    status: Mapped[str] = mapped_column(Text, server_default="running")
    error: Mapped[str | None] = mapped_column(Text)
    files_hash: Mapped[str | None] = mapped_column(Text)


class CalcPrefill(_AppTable):
    __tablename__ = "calc_prefills"
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class LandedCostEstimate(_AppTable):
    __tablename__ = "landed_cost_estimates"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    company_id: Mapped[str] = mapped_column(UUID)
    name: Mapped[str] = mapped_column(Text)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    fx_day: Mapped[date | None] = mapped_column(Date)
    tariff_checked_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _ts()


class ToolUsageDaily(_AppTable):
    __tablename__ = "tool_usage_daily"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    tool: Mapped[str] = mapped_column(Text, primary_key=True)
    runs: Mapped[int] = mapped_column(Integer, server_default="0")
    visitors: Mapped[int] = mapped_column(Integer, server_default="0")


class ToolSeen(_AppTable):
    __tablename__ = "tool_seen"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    tool: Mapped[str] = mapped_column(Text, primary_key=True)
    visitor_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)


class SupportTicket(_AppTable):
    __tablename__ = "support_tickets"
    id: Mapped[str] = _id()
    ref: Mapped[str] = mapped_column(Text)
    user_id: Mapped[str | None] = mapped_column(UUID)
    company_id: Mapped[str | None] = mapped_column(UUID)
    name_enc: Mapped[bytes] = mapped_column(LargeBinary)
    email_enc: Mapped[bytes] = mapped_column(LargeBinary)
    email_hash: Mapped[bytes] = mapped_column(LargeBinary)
    topic: Mapped[str] = mapped_column(Text)
    linked_kind: Mapped[str | None] = mapped_column(Text)
    linked_ref: Mapped[str | None] = mapped_column(Text)
    linked_id: Mapped[str | None] = mapped_column(UUID)
    error_ref: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="new")
    ip_hash: Mapped[bytes] = mapped_column(LargeBinary)
    idem_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class SupportAttachment(_AppTable):
    __tablename__ = "support_attachments"
    id: Mapped[str] = _id()
    ticket_id: Mapped[str | None] = mapped_column(UUID)
    storage_key: Mapped[str] = mapped_column(Text)
    original_name: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Text)
    uploader_hash: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class ContentFeedback(_AppTable):
    __tablename__ = "content_feedback"
    id: Mapped[str] = _id()
    page_key: Mapped[str] = mapped_column(Text)
    vote: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[str | None] = mapped_column(UUID)
    visitor_hash: Mapped[bytes] = mapped_column(LargeBinary)
    day: Mapped[date] = mapped_column(Date, server_default=text("current_date"))
    created_at: Mapped[datetime] = _ts()


class FeedbackSeen(_AppTable):
    __tablename__ = "feedback_seen"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    page_key: Mapped[str] = mapped_column(Text, primary_key=True)
    visitor_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)

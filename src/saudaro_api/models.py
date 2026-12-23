"""Table definitions for the private `app` schema (mirrors migrations/versions). All queries go through these."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

UUID = Uuid(as_uuid=False)  # ids travel as plain strings
_NOW = func.now()


class Base(DeclarativeBase):
    pass


class _AppTable(Base):
    __abstract__ = True
    __table_args__ = {"schema": "app"}  # noqa: RUF012


class Profile(_AppTable):
    __tablename__ = "profiles"
    id: Mapped[str] = mapped_column(UUID, primary_key=True)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    full_name: Mapped[str] = mapped_column(Text)
    job_title: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    avatar_path: Mapped[str | None] = mapped_column(Text)
    display_currency: Mapped[str] = mapped_column(Text, server_default="USD")
    language: Mapped[str] = mapped_column(Text, server_default="en")
    time_zone: Mapped[str] = mapped_column(Text, server_default="UTC")
    is_staff: Mapped[bool] = mapped_column(Boolean, server_default="false")  # read-only for the API role
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class Company(_AppTable):
    __tablename__ = "companies"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    legal_name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    country: Mapped[str] = mapped_column(String(2))
    city: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    registration_no_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    registration_no_last4: Mapped[str | None] = mapped_column(Text)
    tax_no_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    tax_no_last4: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="unverified")
    business_type: Mapped[str | None] = mapped_column(Text)
    registration_no_hash: Mapped[str | None] = mapped_column(Text)
    # Written only by app.set_company_level(); the API role has no UPDATE right on these two columns.
    verification_level: Mapped[int] = mapped_column(Integer, server_default="0")
    verified_until: Mapped[date | None] = mapped_column(Date)
    referred_by_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class CompanyMember(_AppTable):
    __tablename__ = "company_members"
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    role: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class Invitation(_AppTable):
    __tablename__ = "invitations"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    company_id: Mapped[str] = mapped_column(UUID, ForeignKey("app.companies.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    invited_by: Mapped[str] = mapped_column(UUID)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class NotificationPreference(_AppTable):
    __tablename__ = "notification_preferences"
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    event_key: Mapped[str] = mapped_column(Text, primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean)


class AuditLog(_AppTable):
    """The API may only add rows here (no read, update or delete), so ids and times are made by the app."""

    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(UUID, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_user_id: Mapped[str | None] = mapped_column(UUID)
    company_id: Mapped[str | None] = mapped_column(UUID)
    action: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    request_id: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB)


class RateLimit(_AppTable):
    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FxRate(_AppTable):
    __tablename__ = "fx_rates"
    quote: Mapped[str] = mapped_column(Text, primary_key=True)
    rate: Mapped[float] = mapped_column(Numeric(24, 10))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(Text)


__all__ = [
    "AuditLog",
    "Base",
    "Company",
    "CompanyMember",
    "FxRate",
    "Invitation",
    "NotificationPreference",
    "Profile",
    "RateLimit",
]

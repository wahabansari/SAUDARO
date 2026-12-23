"""Two-step verification tables (mirrors migrations/versions/0010_mfa_security.py)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Text, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


def _id() -> Mapped[str]:
    return mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))


class MfaFactor(_AppTable):
    __tablename__ = "mfa_factors"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    factor_id: Mapped[str] = mapped_column(Text, unique=True)
    friendly_name: Mapped[str] = mapped_column(Text, server_default="Authenticator app")
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfaRecoveryCode(_AppTable):
    __tablename__ = "mfa_recovery_codes"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    code_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SecurityEvent(_AppTable):
    __tablename__ = "security_events"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    type: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class MfaAttempt(_AppTable):
    __tablename__ = "mfa_attempts"
    id: Mapped[str] = _id()
    user_id: Mapped[str | None] = mapped_column(UUID)
    ip: Mapped[str | None] = mapped_column(INET)
    kind: Mapped[str] = mapped_column(Text)
    success: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class CompanySettings(_AppTable):
    __tablename__ = "company_settings"
    company_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    require_team_mfa: Mapped[bool] = mapped_column(Boolean, server_default="false")
    require_team_mfa_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class AuthSessionRow(_AppTable):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = _id()
    user_id: Mapped[str] = mapped_column(UUID)
    session_id: Mapped[str] = mapped_column(Text)
    device_hash: Mapped[str] = mapped_column(Text)
    device: Mapped[str] = mapped_column(Text)
    browser: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)

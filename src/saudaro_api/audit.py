"""Append-only audit trail. Written in the same transaction as the action it records."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.models import AuditLog

# Names of the security events (doc section 9).
SIGNUP = "auth.signup"
LOGIN_SUCCESS = "auth.login_success"
LOGIN_FAILURE = "auth.login_failure"
LOGIN_LOCKED = "auth.login_locked"
LOGOUT = "auth.logout"
REFRESH_REUSE = "auth.refresh_reuse"
PASSWORD_RESET_REQUESTED = "auth.password_reset_requested"  # nosec B105 - an event name
PASSWORD_RESET_COMPLETED = "auth.password_reset_completed"  # nosec B105
PASSWORD_CHANGED = "auth.password_changed"  # nosec B105
EMAIL_VERIFIED = "auth.email_verified"
PROFILE_UPDATED = "profile.updated"
COMPANY_UPDATED = "company.updated"
COMPANY_NUMBERS_REVEALED = "company.numbers_revealed"
INVITATION_SENT = "invitation.sent"
INVITATION_ACCEPTED = "invitation.accepted"
INVITATION_CANCELLED = "invitation.cancelled"
MEMBER_ROLE_CHANGED = "member.role_changed"
MEMBER_REMOVED = "member.removed"

# Module 2 (doc section 9).
STORE_CREATED = "store.created"
STORE_PUBLISHED = "store.published"
PRODUCT_PUBLISHED = "product.published"
PRODUCT_REMOVED = "product.removed"
DOCUMENT_LINK_CREATED = "document.link_created"
VERIFICATION_SUBMITTED = "verification.submitted"
VERIFICATION_PAPER_OPENED = "verification.paper_opened"
VERIFICATION_PAPER_DECIDED = "verification.paper_decided"
VERIFICATION_LEVEL_CHANGED = "verification.level_changed"
VERIFICATION_OPENED = "verification.application_opened"
VERIFICATION_WITHDRAWN = "verification.application_withdrawn"
STORE_SUSPENDED = "store.suspended"
PRODUCT_TAKEDOWN = "product.takedown"
REVIEW_HIDDEN = "review.hidden"
REPORT_RESOLVED = "report.resolved"
CERTIFICATE_DECIDED = "certificate.decided"


async def write(
    session: AsyncSession,
    action: str,
    *,
    actor_user_id: str | None = None,
    company_id: str | None = None,
    ip: str | None = None,
    request_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """`metadata` carries field names and ids only; never passwords, tokens or full numbers."""
    await session.execute(
        insert(AuditLog).values(
            id=str(uuid.uuid4()),
            at=datetime.now(UTC),
            actor_user_id=actor_user_id,
            company_id=company_id,
            action=action,
            ip=ip,
            request_id=request_id,
            meta=metadata or {},
        )
    )

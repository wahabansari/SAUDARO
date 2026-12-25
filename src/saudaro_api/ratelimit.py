"""Fixed-window counters and locks kept in Postgres (app.rate_limits), so no Redis is needed."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.errors import AppError
from saudaro_api.models import RateLimit


@dataclass(frozen=True)
class Limit:
    name: str
    max_hits: int
    window_seconds: int
    # True: the try that reaches the limit starts a lock for one window (login: 5 wrong passwords lock the email).
    # False: tries above the limit are refused until the window ends.
    lock_on_reach: bool = False
    lock_seconds: int | None = None  # how long the lock lasts when it differs from the window


# Doc section 7.
LOGIN_FAILS_PER_EMAIL = Limit("login_email", 5, 900, lock_on_reach=True)
LOGIN_ATTEMPTS_PER_IP = Limit("login_ip", 20, 900)
SIGNUP_PER_IP = Limit("signup_ip", 5, 3600)
PASSWORD_CHECK_PER_IP = Limit("password_check_ip", 30, 900)
EMAIL_ACTION_PER_ADDRESS = Limit("email_action", 3, 3600)  # forgot password and resend verification
INVITE_PREVIEW_PER_IP = Limit("invite_preview_ip", 30, 900)
INVITES_PER_COMPANY = Limit("invites_company", 20, 86400)
REQUESTS_PER_USER = Limit("requests_user", 120, 60)
# Module 2, doc section 9.
LIST_GUEST = Limit("list_guest", 60, 60)
LIST_USER = Limit("list_user", 120, 60)
DETAIL_GUEST = Limit("detail_guest", 60, 60)
DETAIL_USER = Limit("detail_user", 240, 60)
DOCUMENT_LINK_PER_USER = Limit("doc_link_user", 30, 3600)
REPORTS_PER_USER = Limit("reports_user", 10, 86400)
UPLOADS_PER_STORE = Limit("uploads_store", 60, 3600)
VIEWS_GUEST = Limit("views_guest", 120, 3600)
VIEWS_USER = Limit("views_user", 240, 3600)
# Module 3, doc section 9. New companies (first 7 days) get the lower limits.
RFQ_CREATE = Limit("rfq_create", 10, 86400)
RFQ_CREATE_NEW = Limit("rfq_create_new", 3, 86400)
RFQ_PUBLISH = Limit("rfq_publish", 10, 86400)
QUOTE_SEND = Limit("quote_send", 50, 86400)
QUOTE_SEND_NEW = Limit("quote_send_new", 10, 86400)
RFQ_QUESTION = Limit("rfq_question", 10, 86400)
MATCH_PREVIEW = Limit("match_preview", 30, 3600)
FILE_UPLOADS = Limit("file_uploads", 30, 3600)
MESSAGE_SEND = Limit("message_send", 60, 60)
THREAD_CREATE = Limit("thread_create", 30, 86400)
TYPING = Limit("typing", 1, 3)
SAMPLE_REQUEST = Limit("sample_request", 10, 86400)

# Module 4 (doc section 9).
PAYMENT_REVEAL = Limit("payment_reveal", 20, 3600)  # per user
ORDER_UPLOADS = Limit("order_uploads", 60, 3600)  # per user: proofs, documents, evidence
PAYMENT_DECISIONS = Limit("payment_decisions", 60, 3600)  # per company: confirm and reject payments
DISPUTE_SEND = Limit("dispute_send", 5, 86400)  # per company
REAUTH_TRIES = Limit("reauth", 5, 900, lock_on_reach=True)  # per user: 5 wrong passwords lock 15 minutes
# Two-step verification: 5 wrong codes in 10 minutes lock for 15 minutes, counted per user and per address.
MFA_FAILS_USER = Limit("mfa_user", 5, 600, lock_on_reach=True, lock_seconds=900)
MFA_FAILS_IP = Limit("mfa_ip", 5, 600, lock_on_reach=True, lock_seconds=900)
RECOVERY_FAILS_USER = Limit("recovery_user", 5, 600, lock_on_reach=True, lock_seconds=900)
RECOVERY_FAILS_IP = Limit("recovery_ip", 5, 600, lock_on_reach=True, lock_seconds=900)
ZIP_DOWNLOAD = Limit("zip_download", 5, 3600)  # per user
# Module 5
INVOICE_SEND = Limit("invoice_send", 20, 3600)  # per company
INVOICE_CALCULATE = Limit("invoice_calc", 60, 60)  # per user
INVOICE_DRAFTS = Limit("invoice_drafts", 120, 60)  # per user
EXPORTS = Limit("exports", 5, 3600)  # per company
IMPORT_JOBS = Limit("import_jobs", 5, 3600)  # per company
INVITE_EMAILS = Limit("invite_emails", 20, 86400)  # per company
VISIT_BEACON = Limit("visit_beacon", 120, 60)  # per store
VERIFY_LOOKUP = Limit("verify_lookup", 60, 60)  # per guest address


# Module 6 (doc section 6): public routes, counted per caller address.
REF_READ = Limit("ref_read", 300, 60)
REF_SEARCH = Limit("ref_search", 120, 60)
LANDED_CALC = Limit("landed_calc", 60, 60)
PREFILL_MAKE = Limit("prefill_make", 20, 3600)
SUPPORT_UPLOAD = Limit("support_upload", 20, 3600)
TICKET_IP = Limit("ticket_ip", 5, 3600)
TICKET_EMAIL = Limit("ticket_email", 10, 86400)
TICKET_CONFIRM_EMAIL = Limit("ticket_confirm", 3, 86400)
FEEDBACK_VOTE = Limit("feedback_vote", 30, 3600)


def rate_limited(retry_after: int) -> AppError:
    return AppError(
        "AUTH_RATE_LIMITED", "Too many tries. Please wait and try again.", 429, extra={"retry_after": retry_after}
    )


def _key(limit: Limit, subject: str) -> str:
    return f"{limit.name}:{subject}"[:200]


def _seconds_until(moment: datetime, now: datetime) -> int:
    return max(math.ceil((moment - now).total_seconds()), 1)


async def seconds_locked(session: AsyncSession, limit: Limit, subject: str) -> int | None:
    """Reads without counting: seconds left on a lock, or None."""
    row = (
        await session.execute(
            select(func.max(RateLimit.locked_until), func.now()).where(
                RateLimit.key == _key(limit, subject), RateLimit.locked_until > func.now()
            )
        )
    ).one()
    return _seconds_until(row[0], row[1]) if row[0] else None


async def hit(session: AsyncSession, limit: Limit, subject: str) -> int | None:
    """Counts one try. Returns None while allowed, or the seconds to wait."""
    if (left := await seconds_locked(session, limit, subject)) is not None:
        return left
    window = limit.window_seconds
    start = func.to_timestamp(func.floor(func.extract("epoch", func.now()) / window) * window)
    statement = pg_insert(RateLimit).values(key=_key(limit, subject), window_start=start, count=1)
    row = (
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[RateLimit.key, RateLimit.window_start], set_={"count": RateLimit.count + 1}
            ).returning(RateLimit.count, RateLimit.window_start, func.now())
        )
    ).one()
    hits, window_start, now = row[0], row[1], row[2]
    window_end = window_start + timedelta(seconds=window)
    if limit.lock_on_reach and hits > limit.max_hits:
        return _seconds_until(window_end, now)  # parallel tries that slipped past the lock check are refused here
    reached = hits >= limit.max_hits if limit.lock_on_reach else hits > limit.max_hits
    if not reached:
        return None
    if limit.lock_on_reach:
        await session.execute(
            update(RateLimit)
            .where(RateLimit.key == _key(limit, subject), RateLimit.window_start == window_start)
            .values(locked_until=func.now() + timedelta(seconds=limit.lock_seconds or window))
        )
        # The try that reached the limit was still a normal (wrong) try; the lock applies from the next one.
        return None
    return _seconds_until(window_end, now)


async def clear(session: AsyncSession, limit: Limit, subject: str) -> None:
    """Forgets a subject's counters, for example after a correct password."""
    await session.execute(delete(RateLimit).where(RateLimit.key == _key(limit, subject)))


async def purge_old(session: AsyncSession) -> int:
    result = await session.execute(
        delete(RateLimit).where(
            RateLimit.window_start < func.now() - timedelta(days=2),
            (RateLimit.locked_until.is_(None)) | (RateLimit.locked_until < func.now()),
        )
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


__all__ = ["Limit", "clear", "hit", "purge_old", "rate_limited", "seconds_locked"]

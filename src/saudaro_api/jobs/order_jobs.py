"""Module 4 scheduled jobs (doc section 8). Each one takes an advisory lock, so two copies never overlap, and each one
is safe to run twice: a reminder is written down before it is counted, and a state change checks the state first.

Run as `python -m saudaro_api.jobs.chat_jobs <name>`; the names are in `JOBS`.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import dispute_core as dp
from saudaro_api import order_base as ob
from saudaro_api import order_core as oc
from saudaro_api.config import Settings
from saudaro_api.db.session import Database
from saudaro_api.logging import get_logger
from saudaro_api.models_chat import Outbox, ReminderSent
from saudaro_api.models_orders import (
    Dispute,
    DisputeEvidence,
    Order,
    OrderDocument,
    OrderDocumentFile,
    OrderReview,
    OrderTask,
    PaymentProof,
    PaymentStep,
    Refund,
)
from saudaro_api.security import FieldCrypto

log = get_logger(__name__)
DUE_SOON = timedelta(days=2)
PROOF_WAIT = timedelta(days=2)
DOC_SOON = timedelta(days=3)
REFUND_WAIT = timedelta(days=3)
TASK_NOTICE_GAP = timedelta(days=1)
DRAFT_AGE = timedelta(days=90)


async def _locked(session: AsyncSession, name: str) -> bool:
    got = await session.execute(text("SELECT pg_try_advisory_xact_lock(hashtext(:name))"), {"name": name})
    return bool(got.scalar_one())


async def _order(session: AsyncSession, order_id: str) -> Order:
    return (
        await session.execute(
            select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()


async def _once(session: AsyncSession, kind: str, ref: str) -> bool:
    """True the first time a (kind, ref) is seen, False after: the guard that keeps a reminder from going out twice."""
    found = (
        await session.execute(select(ReminderSent.ref).where(ReminderSent.kind == kind, ReminderSent.ref == ref))
    ).first()
    if found is not None:
        return False
    session.add(ReminderSent(kind=kind, ref=ref))
    await session.flush()
    return True


# ------------------------------------------------------------------ orders
async def auto_complete_orders(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "auto_complete_orders"):
            return 0
        ids = (
            (
                await session.execute(
                    select(Order.id).where(
                        Order.status == "delivered", Order.dispute_open.is_(False), Order.auto_complete_at <= now
                    )
                )
            )
            .scalars()
            .all()
        )
        for order_id in ids:
            order = await _order(session, order_id)
            if await oc.auto_complete(session, order):
                done += 1
    return done


async def task_reminders(database: Database, now: datetime | None = None) -> int:
    """One notice per task per day while it is overdue or due within a day."""
    now = now or datetime.now(UTC)
    sent = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "task_reminders"):
            return 0
        rows = (
            (
                await session.execute(
                    select(OrderTask).where(
                        OrderTask.status == "open",
                        OrderTask.due_at.is_not(None),
                        OrderTask.due_at <= now + timedelta(days=1),
                        or_(OrderTask.reminded_at.is_(None), OrderTask.reminded_at <= now - TASK_NOTICE_GAP),
                    )
                )
            )
            .scalars()
            .all()
        )
        for task in rows:
            order = await _order(session, task.order_id)
            if order.status in ("completed", "cancelled"):
                continue
            task.reminded_at = now
            await session.flush()
            await ob.tell(session, order, task.side, "order.task_reminder")
            sent += 1
    return sent


async def document_due(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    sent = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "document_due"):
            return 0
        rows = (
            (
                await session.execute(
                    select(OrderDocument).where(
                        OrderDocument.status == "needed",
                        OrderDocument.required.is_(True),
                        OrderDocument.due_at.is_not(None),
                        OrderDocument.due_at <= now + DOC_SOON,
                    )
                )
            )
            .scalars()
            .all()
        )
        for doc in rows:
            order = await _order(session, doc.order_id)
            if order.status in ("completed", "cancelled") or not await _once(session, "doc_due", doc.id):
                continue
            side = ob.BUYER if doc.uploader == "buyer" else ob.SELLER
            if doc.uploader == "either":
                side = ob.SELLER
            await ob.tell(session, order, side, "order.document_due", extra={"code": doc.code})
            sent += 1
    return sent


# ------------------------------------------------------------------ payments
async def payment_reminders(database: Database, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    counts = {"due_soon": 0, "overdue": 0, "proof_waiting": 0}
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "payment_reminders"):
            return counts
        steps = (
            (
                await session.execute(
                    select(PaymentStep).where(
                        PaymentStep.status.in_(("due", "partial")),
                        PaymentStep.due_at.is_not(None),
                        or_(
                            and_(PaymentStep.due_at <= now + DUE_SOON, PaymentStep.due_soon_notified_at.is_(None)),
                            and_(PaymentStep.due_at < now, PaymentStep.overdue_notified_at.is_(None)),
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        for step in steps:
            order = await _order(session, step.order_id)
            if order.status in ("completed", "cancelled"):
                continue
            await session.refresh(step)
            if step.due_at is not None and step.due_at < now and step.overdue_notified_at is None:
                step.overdue_notified_at = now
                if step.due_soon_notified_at is None:
                    step.due_soon_notified_at = now
                await ob.tell(session, order, ob.BUYER, "payment.overdue", extra={"step": step.position})
                await ob.tell(session, order, ob.SELLER, "payment.overdue", extra={"step": step.position})
                counts["overdue"] += 1
            elif step.due_soon_notified_at is None:
                step.due_soon_notified_at = now
                await ob.tell(session, order, ob.BUYER, "payment.due_soon", extra={"step": step.position})
                counts["due_soon"] += 1
        proofs = (
            (
                await session.execute(
                    select(PaymentProof).where(
                        PaymentProof.status == "pending", PaymentProof.created_at <= now - PROOF_WAIT
                    )
                )
            )
            .scalars()
            .all()
        )
        for proof in proofs:
            order = await _order(session, proof.order_id)
            if await _once(session, "proof_waiting", proof.id):
                await ob.tell(session, order, ob.SELLER, "payment.proof_sent")
                counts["proof_waiting"] += 1
    return counts


async def refund_reminders(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    sent = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "refund_reminders"):
            return 0
        rows = (
            (
                await session.execute(
                    select(Refund).where(
                        Refund.status.in_(("owed", "sent", "disputed")),
                        Refund.updated_at <= now - REFUND_WAIT,
                        or_(Refund.reminded_at.is_(None), Refund.reminded_at <= now - REFUND_WAIT),
                    )
                )
            )
            .scalars()
            .all()
        )
        for refund in rows:
            order = await _order(session, refund.order_id)
            refund.reminded_at = now
            side = ob.BUYER if refund.status == "sent" else ob.SELLER
            await ob.tell(session, order, side, "refund.reminder")
            sent += 1
    return sent


# ------------------------------------------------------------------ disputes, passport, housekeeping
async def dispute_deadlines(database: Database, now: datetime | None = None) -> dict[str, int]:
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "dispute_deadlines"):
            return {}
        return await dp.run_deadlines(session, now or datetime.now(UTC))


async def refresh_passport_stats(database: Database) -> int:
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "refresh_passport_stats"):
            return 0
        return int((await session.execute(text("SELECT app.rebuild_store_stats()"))).scalar_one())


async def cleanup_drafts(database: Database, now: datetime | None = None) -> dict[str, int]:
    """Dispute and review drafts older than 90 days. Their staged files are removed by the orphan sweep."""
    cutoff = (now or datetime.now(UTC)) - DRAFT_AGE
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "cleanup_drafts"):
            return {}
        disputes = await session.execute(delete(Dispute).where(Dispute.status == "draft", Dispute.updated_at < cutoff))
        reviews = await session.execute(
            delete(OrderReview).where(OrderReview.status == "draft", OrderReview.updated_at < cutoff)
        )
        stale = await session.execute(
            update(PaymentProof)
            .where(PaymentProof.status == "withdrawn", PaymentProof.created_at < cutoff)
            .values(status="withdrawn")
        )
        _ = stale
    return {
        "disputes": disputes.rowcount,  # type: ignore[attr-defined]
        "reviews": reviews.rowcount,  # type: ignore[attr-defined]
    }


async def dead_letter_alert(database: Database) -> int:
    """Counts parked outbox rows. A non-zero count is logged at error level so the host's alerting sees it."""
    async with database.sessionmaker() as session:
        count = int(
            (
                await session.execute(select(func.count()).select_from(Outbox).where(Outbox.dead_at.is_not(None)))
            ).scalar_one()
        )
    if count:
        log.error("outbox_dead_letters", count=count)
    return count


async def order_file_keys(session: AsyncSession) -> set[str]:
    """Every Module 4 file a row points to, so the orphan sweep keeps them (staged uploads are not exempt)."""
    keys: set[str] = set()
    for column in (
        PaymentProof.file_key,
        Refund.proof_file_key,
        OrderDocumentFile.file_key,
        DisputeEvidence.file_key,
        Dispute.snapshot_key,
    ):
        keys |= {k for k in (await session.execute(select(column))).scalars() if k}
    for photos in (await session.execute(select(OrderReview.photos))).scalars():
        keys |= set(photos or [])
    return keys


def install_handlers(settings: Settings) -> None:
    """Registers the `deal.agreed` handler (a deal becomes an order). Called by the worker entry point and by tests."""
    from saudaro_api.jobs import chat_jobs

    crypto = FieldCrypto(settings.field_enc_keys.get_secret_value())

    async def on_deal_agreed(session: AsyncSession, payload: dict[str, Any]) -> None:
        await oc.handle_deal_agreed(session, crypto, payload)

    chat_jobs.HANDLERS["deal.agreed"] = on_deal_agreed


JOBS: dict[str, Callable[[Database], Awaitable[Any]]] = {
    "auto_complete_orders": auto_complete_orders,
    "payment_reminders": payment_reminders,
    "task_reminders": task_reminders,
    "document_due": document_due,
    "dispute_deadlines": dispute_deadlines,
    "refresh_passport_stats": refresh_passport_stats,
    "refund_reminders": refund_reminders,
    "cleanup_drafts": cleanup_drafts,
    "dead_letter_alert": dead_letter_alert,
}

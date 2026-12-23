"""Disputes (doc 5.9): the state machine, the hold on payments, the sealed thread snapshot, staff proposals,
deadlines in working days and the effects of a resolution. Saudaro never moves money; a refund is a row that the
seller marks sent and the buyer confirms."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import money
from saudaro_api import order_base as ob
from saudaro_api import payment_core as pc
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models_chat import Message, Offer
from saudaro_api.models_orders import (
    Dispute,
    DisputeEvent,
    DisputeEvidence,
    DisputeProposal,
    Order,
    PaymentProof,
    PaymentStep,
)
from saudaro_api.order_core import AUTO_COMPLETE_DAYS
from saudaro_api.order_files import Staged
from saudaro_api.storage import DEAL_BUCKET, Storage
from saudaro_api.workdays import add_working_days, working_days_between

EVIDENCE_PER_SIDE = 20
REPLY_WORKDAYS = 5
REVIEW_WORKDAYS = 3
PROPOSAL_WORKDAYS = 5
CANCELLED_WINDOW_DAYS = 30
ACTIVE = ("open", "responded", "under_review", "proposed")
ALIVE = ("draft", *ACTIVE)
SELLER_KINDS = ("payment", "other")
MAX_PROPOSALS = 2  # staff writes one proposal and may revise it once
AFTER_DISPUTE_COMPLETE_DAYS = 3


def _now() -> datetime:
    return datetime.now(UTC)


def not_allowed(message: str) -> AppError:
    return ob.conflict("DISPUTE_NOT_ALLOWED", message)


def bad_dispute_state() -> AppError:
    return ob.bad_state("The dispute is not in a status that allows this.")


async def number(session: AsyncSession) -> str:
    from saudaro_api.order_core import next_number

    return await next_number(session, "dispute", "DSP")


async def event(
    session: AsyncSession, dispute: Dispute, kind: str, company_id: str | None = None, text: str | None = None
) -> None:
    session.add(DisputeEvent(dispute_id=dispute.id, kind=kind, actor_company_id=company_id, text=text))
    dispute.updated_at = _now()
    await session.flush()


async def load(
    session: AsyncSession, dispute_id: str, company_id: str, *, lock: bool = False
) -> tuple[Dispute, Order, str]:
    """The dispute, its order (locked first, always) and my side. Strangers get NOT_FOUND."""
    did = ob.uuid_or_404(dispute_id)
    order_id = (await session.execute(select(Dispute.order_id).where(Dispute.id == did))).scalar_one_or_none()
    if order_id is None:
        raise ob.not_found()
    order, side = await ob.load_order(session, order_id, company_id, lock=lock)
    stmt = select(Dispute).where(Dispute.id == did)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    dispute = (await session.execute(stmt)).scalar_one()
    if dispute.status == "draft" and dispute.raised_by_company_id != company_id:
        raise ob.not_found()  # a draft belongs to the company that is writing it
    return dispute, order, side


async def load_staff(session: AsyncSession, dispute_id: str) -> tuple[Dispute, Order]:
    did = ob.uuid_or_404(dispute_id)
    order_id = (await session.execute(select(Dispute.order_id).where(Dispute.id == did))).scalar_one_or_none()
    if order_id is None:
        raise ob.not_found()
    order = (
        await session.execute(
            select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()
    dispute = (
        await session.execute(
            select(Dispute).where(Dispute.id == did).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()
    return dispute, order


# ------------------------------------------------------------------ draft and send
def check_kind(side: str, kind: str) -> None:
    if side == ob.SELLER and kind not in SELLER_KINDS:
        raise ob.field_errors(
            [{"field": "kind", "message": "A seller can report a payment problem or something else."}]
        )


def check_amount(order: Order, amount: Decimal | None) -> None:
    if amount is not None and amount > order.total:
        raise ob.field_errors([{"field": "amount_affected", "message": "This is more than the order total."}])


def check_allowed(order: Order, kind: str) -> None:
    if order.status == "completed":
        raise not_allowed("A completed order cannot get a new dispute.")
    if order.status == "cancelled":
        at = order.cancelled_at or _now()
        if kind != "payment" or _now() - at > timedelta(days=CANCELLED_WINDOW_DAYS):
            raise not_allowed("A cancelled order only allows a payment dispute within 30 days.")


async def existing(session: AsyncSession, order_id: str) -> Dispute | None:
    return (
        await session.execute(
            select(Dispute).where(Dispute.order_id == order_id, Dispute.status.in_(ALIVE)).with_for_update()
        )
    ).scalar_one_or_none()


async def create_draft(
    session: AsyncSession,
    order: Order,
    side: str,
    *,
    kind: str,
    description: str,
    preferred_outcome: str,
    amount: Decimal | None,
) -> Dispute:
    check_kind(side, kind)
    check_amount(order, amount)
    check_allowed(order, kind)
    if await existing(session, order.id) is not None:
        raise ob.conflict("DISPUTE_EXISTS", "This order already has an open dispute.")
    row = Dispute(
        number=await number(session),
        order_id=order.id,
        raised_by_company_id=ob.company_of(order, side),
        against_company_id=ob.company_of(order, ob.other(side)),
        kind=kind,
        description=description,
        preferred_outcome=preferred_outcome,
        amount_affected=amount,
        currency=order.currency,
    )
    session.add(row)
    await session.flush()
    return row


async def edit_draft(
    session: AsyncSession, order: Order, side: str, dispute: Dispute, fields: dict[str, Any]
) -> Dispute:
    if dispute.status != "draft":
        raise bad_dispute_state()
    kind = fields.get("kind", dispute.kind)
    check_kind(side, kind)
    if "amount_affected" in fields:
        check_amount(order, fields["amount_affected"])
    for key, value in fields.items():
        setattr(dispute, key, value)
    check_allowed(order, dispute.kind)
    dispute.updated_at = _now()
    await session.flush()
    return dispute


async def _snapshot(session: AsyncSession, storage: Storage, order: Order, dispute: Dispute) -> None:
    """The thread, the offers and the payment records as they are now, sealed with a hash so nothing can be
    deleted or edited later. Bank details and receipts are never in it."""
    messages = (
        (
            await session.execute(
                select(Message).where(Message.thread_id == order.thread_id).order_by(Message.created_at)
            )
        )
        .scalars()
        .all()
        if order.thread_id
        else []
    )
    offers = (
        (await session.execute(select(Offer).where(Offer.thread_id == order.thread_id).order_by(Offer.created_at)))
        .scalars()
        .all()
        if order.thread_id
        else []
    )
    steps = await pc.steps_of(session, order.id)
    proofs = (await session.execute(select(PaymentProof).where(PaymentProof.order_id == order.id))).scalars().all()

    def row(obj: Any, columns: tuple[str, ...]) -> dict[str, Any]:
        return {c: _plain(getattr(obj, c, None)) for c in columns}

    document = {
        "order": order.number,
        "dispute": dispute.number,
        "sealed_at": _now().isoformat(),
        "messages": [row(m, ("id", "sender_company_id", "type", "body", "created_at", "hidden_at")) for m in messages],
        "offers": [row(o, ("id", "status", "price", "qty", "unit", "currency", "incoterm", "created_at")) for o in offers],
        "payment_steps": [row(s, ("position", "label", "amount", "status", "confirmed_amount")) for s in steps],
        "payment_proofs": [row(p, ("milestone_id", "amount", "paid_on", "status", "received_amount", "created_at")) for p in proofs],
    }  # fmt: skip
    data = json.dumps(document, sort_keys=True, ensure_ascii=False).encode()
    digest = hashlib.sha256(data).hexdigest()
    key = f"orders/{order.id}/disputes/{dispute.id}/thread.json"
    await storage.put(DEAL_BUCKET, key, data, "application/json")
    dispute.snapshot_key, dispute.snapshot_sha256 = key, digest
    session.add(
        DisputeEvidence(
            dispute_id=dispute.id, side="system", file_key=key, file_sha256=digest, name="thread-snapshot.json",
            mime="application/json", kind="thread_snapshot",
        )
    )  # fmt: skip
    await session.flush()


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value if value is None or isinstance(value, str | int | float | bool) else str(value)


async def send(
    session: AsyncSession, storage: Storage, order: Order, side: str, member: Member, dispute: Dispute
) -> Dispute:
    if dispute.status != "draft" or dispute.raised_by_company_id != ob.company_of(order, side):
        raise bad_dispute_state()
    if len(dispute.description) < 20:
        raise ob.field_errors([{"field": "description", "message": "Describe the problem in at least 20 characters."}])
    check_allowed(order, dispute.kind)
    now = _now()
    dispute.status, dispute.sent_at = "open", now
    dispute.response_due_at = add_working_days(now, REPLY_WORKDAYS)
    order.dispute_open = True
    await _snapshot(session, storage, order, dispute)
    await pc.hold_steps(session, order)
    other = ob.other(side)
    await ob.open_task(session, order, other, "respond_dispute", "task.respond_dispute", ref_id=dispute.id,
                       due_at=dispute.response_due_at)  # fmt: skip
    await event(session, dispute, "opened", ob.company_of(order, side))
    await ob.log(session, order, "dispute.opened", side=side, user_id=member.user_id,
                 data={"dispute_id": dispute.id, "number": dispute.number})  # fmt: skip
    await ob.tell(session, order, None, "dispute.opened", actor_side=side, extra={"dispute_id": dispute.id})
    await ob.touch(session, order)
    await emit(session, order, dispute)
    return dispute


async def emit(session: AsyncSession, order: Order, dispute: Dispute) -> None:
    await ob.emit(session, order, "dispute.updated", dispute_id=dispute.id)
    await ob.emit(session, order)


# ------------------------------------------------------------------ evidence and reply
async def add_evidence(
    session: AsyncSession, order: Order, side: str, member: Member, dispute: Dispute, staged: Staged, *, kind: str,
    note: str | None,
) -> DisputeEvidence:  # fmt: skip
    if dispute.status not in ALIVE:
        raise bad_dispute_state()
    count = (
        await session.execute(
            select(func.count()).where(
                DisputeEvidence.dispute_id == dispute.id,
                DisputeEvidence.side == side,
                DisputeEvidence.kind != "thread_snapshot",
            )
        )
    ).scalar_one()
    if count >= EVIDENCE_PER_SIDE:
        raise ob.conflict("EVIDENCE_LIMIT", "Each side can add 20 files.")
    row = DisputeEvidence(
        dispute_id=dispute.id, side=side, file_key=staged.key, file_sha256=staged.sha256, name=staged.name,
        mime=staged.mime, kind=kind, note=note, uploaded_by=member.user_id,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    if dispute.status != "draft":
        await event(session, dispute, "evidence_added", ob.company_of(order, side))
        await ob.tell(
            session, order, ob.other(side), "dispute.evidence", actor_side=side, extra={"dispute_id": dispute.id}
        )
        await emit(session, order, dispute)
    return row


async def remove_evidence(session: AsyncSession, side: str, member: Member, dispute: Dispute, evidence_id: str) -> None:
    row = (
        await session.execute(
            select(DisputeEvidence).where(
                DisputeEvidence.id == ob.uuid_or_404(evidence_id), DisputeEvidence.dispute_id == dispute.id
            )
        )
    ).scalar_one_or_none()
    if row is None or row.side != side:
        raise ob.not_found()
    if dispute.status != "draft":
        raise bad_dispute_state()
    await session.delete(row)
    await session.flush()


async def reply(session: AsyncSession, order: Order, side: str, member: Member, dispute: Dispute, text: str) -> Dispute:
    if dispute.status != "open" or dispute.against_company_id != ob.company_of(order, side):
        raise bad_dispute_state()
    now = _now()
    dispute.reply_text, dispute.replied_at, dispute.status = text, now, "responded"
    dispute.review_due_at = add_working_days(now, REVIEW_WORKDAYS)
    await ob.close_tasks(session, order.id, "respond_dispute", ref_id=dispute.id)
    await event(session, dispute, "store_replied", ob.company_of(order, side))
    await ob.log(session, order, "dispute.replied", side=side, user_id=member.user_id, data={"dispute_id": dispute.id})
    await ob.tell(session, order, ob.other(side), "dispute.replied", actor_side=side, extra={"dispute_id": dispute.id})
    await emit(session, order, dispute)
    return dispute


async def request_review(session: AsyncSession, order: Order, side: str, member: Member, dispute: Dispute) -> Dispute:
    if dispute.status not in ("open", "responded"):
        raise bad_dispute_state()
    dispute.status = "under_review"
    await ob.close_tasks(session, order.id, "respond_dispute", ref_id=dispute.id)
    await event(session, dispute, "review_started", ob.company_of(order, side), "requested by a party")
    await ob.tell(session, order, None, "dispute.review", extra={"dispute_id": dispute.id})
    await emit(session, order, dispute)
    return dispute


# ------------------------------------------------------------------ proposals
async def latest_proposal(session: AsyncSession, dispute_id: str) -> DisputeProposal | None:
    return (
        await session.execute(
            select(DisputeProposal)
            .where(DisputeProposal.dispute_id == dispute_id, DisputeProposal.superseded.is_(False))
            .order_by(DisputeProposal.created_at.desc())
            .limit(1)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def propose(
    session: AsyncSession, order: Order, dispute: Dispute, staff_id: str, *, outcome: str, amount: Decimal | None,
    reason: str, decide_by: datetime | None,
) -> DisputeProposal:  # fmt: skip
    if dispute.status != "under_review":
        raise bad_dispute_state()
    if dispute.proposal_revisions >= MAX_PROPOSALS:
        raise not_allowed("Staff can revise a proposal once. Close the dispute instead.")
    if outcome in ("partial_refund", "full_refund"):
        if amount is None:
            raise ob.field_errors([{"field": "amount", "message": "A refund needs an amount."}])
        if amount > order.total:
            raise ob.field_errors([{"field": "amount", "message": "This is more than the order total."}])
    else:
        amount = None
    now = _now()
    last = await latest_proposal(session, dispute.id)
    if last is not None:
        last.superseded = True
    row = DisputeProposal(
        dispute_id=dispute.id, outcome=outcome, amount=amount, currency=order.currency if amount is not None else None,
        reason=reason, proposed_by_staff_id=staff_id, decide_by=decide_by or add_working_days(now, PROPOSAL_WORKDAYS),
    )  # fmt: skip
    session.add(row)
    dispute.status = "proposed"
    dispute.proposal_revisions += 1
    dispute.proposal_due_at = row.decide_by
    await session.flush()
    for side in (ob.BUYER, ob.SELLER):
        await ob.open_task(session, order, side, "decide_proposal", "task.decide_proposal", ref_id=dispute.id,
                           due_at=row.decide_by)  # fmt: skip
    await event(session, dispute, "proposal_made")
    await ob.tell(session, order, None, "dispute.proposal", extra={"dispute_id": dispute.id})
    await emit(session, order, dispute)
    return row


async def decide(
    session: AsyncSession, order: Order, side: str, member: Member, dispute: Dispute, decision: str
) -> Dispute:
    if dispute.status != "proposed":
        raise bad_dispute_state()
    proposal = await latest_proposal(session, dispute.id)
    if proposal is None:
        raise bad_dispute_state()
    current = proposal.buyer_decision if side == ob.BUYER else proposal.seller_decision
    if current != "pending":
        raise ob.conflict("ORDER_BAD_STATE", "You already answered this proposal.")
    verdict = "accepted" if decision == "accept" else "rejected"
    if side == ob.BUYER:
        proposal.buyer_decision = verdict
    else:
        proposal.seller_decision = verdict
    await session.flush()
    await _close_side_task(session, order, side, dispute)
    if verdict == "rejected":
        dispute.status = "under_review"
        await ob.close_tasks(session, order.id, "decide_proposal", ref_id=dispute.id)
        await event(session, dispute, "proposal_rejected", ob.company_of(order, side))
        await emit(session, order, dispute)
        return dispute
    await event(session, dispute, "proposal_accepted", ob.company_of(order, side))
    if proposal.buyer_decision == "accepted" and proposal.seller_decision == "accepted":
        await resolve(session, order, dispute, proposal.outcome, amount=proposal.amount, note=proposal.reason)
    else:
        await emit(session, order, dispute)
    return dispute


async def _close_side_task(session: AsyncSession, order: Order, side: str, dispute: Dispute) -> None:
    from sqlalchemy import update

    from saudaro_api.models_orders import OrderTask

    await session.execute(
        update(OrderTask)
        .where(OrderTask.order_id == order.id, OrderTask.kind == "decide_proposal", OrderTask.side == side,
               OrderTask.ref_id == dispute.id, OrderTask.status == "open")
        .values(status="done", updated_at=_now())
    )  # fmt: skip


# ------------------------------------------------------------------ closing
async def resolve(
    session: AsyncSession, order: Order, dispute: Dispute, resolution: str, *, amount: Decimal | None = None,
    note: str | None = None, withdrawn: bool = False,
) -> None:  # fmt: skip
    """Every way out of a dispute ends here: flags clear, held steps return, the effects are written."""
    now = _now()
    dispute.status = "withdrawn" if withdrawn else "resolved"
    dispute.resolution = None if withdrawn else resolution
    dispute.resolution_note = note
    dispute.resolved_at = now
    order.dispute_open = False
    await pc.release_steps(session, order)
    await ob.close_tasks(session, order.id, "respond_dispute", ref_id=dispute.id)
    await ob.close_tasks(session, order.id, "decide_proposal", ref_id=dispute.id)
    if not withdrawn:
        if resolution in ("partial_refund", "full_refund") and amount:
            await pc.owe_refund(session, order, amount, dispute_id=dispute.id)
        elif resolution in ("replacement", "more_time"):
            await ob.open_task(session, order, ob.SELLER, "fulfil_resolution", f"task.{resolution}", ref_id=dispute.id)
    if order.status == "delivered":
        order.auto_complete_at = now + timedelta(days=AFTER_DISPUTE_COMPLETE_DAYS)
    elif order.delivered_at is not None and order.status not in ("completed", "cancelled"):
        order.auto_complete_at = now + timedelta(days=AUTO_COMPLETE_DAYS)
    await session.flush()
    await pc.evaluate_unlocks(session, order)
    kind = "withdrawn" if withdrawn else "resolved"
    await event(session, dispute, kind, text=None if withdrawn else resolution)
    await ob.log(session, order, f"dispute.{kind}", data={"dispute_id": dispute.id, "resolution": resolution})
    await ob.tell(session, order, None, f"dispute.{kind}", extra={"dispute_id": dispute.id})
    await ob.touch(session, order)
    await emit(session, order, dispute)


async def agree(session: AsyncSession, order: Order, side: str, dispute: Dispute) -> None:
    if dispute.status not in ACTIVE or dispute.raised_by_company_id != ob.company_of(order, side):
        raise bad_dispute_state()
    await resolve(session, order, dispute, "agreed_between_parties")


async def withdraw(session: AsyncSession, order: Order, side: str, dispute: Dispute) -> None:
    if dispute.status not in ALIVE or dispute.raised_by_company_id != ob.company_of(order, side):
        raise bad_dispute_state()
    was_draft = dispute.status == "draft"
    await resolve(session, order, dispute, "no_action", withdrawn=True)
    if was_draft:
        dispute.sent_at = None


async def close_no_action(session: AsyncSession, order: Order, dispute: Dispute, reason: str) -> None:
    if dispute.status not in ("under_review", "proposed"):
        raise bad_dispute_state()
    await resolve(session, order, dispute, "no_action", note=reason)


async def start_review(session: AsyncSession, order: Order, dispute: Dispute) -> None:
    if dispute.status not in ("open", "responded"):
        raise bad_dispute_state()
    dispute.status = "under_review"
    await event(session, dispute, "review_started")
    await ob.tell(session, order, None, "dispute.review", extra={"dispute_id": dispute.id})
    await emit(session, order, dispute)


async def request_evidence(session: AsyncSession, order: Order, dispute: Dispute, side: str, note: str) -> None:
    if dispute.status not in ACTIVE:
        raise bad_dispute_state()
    await event(session, dispute, "evidence_requested", ob.company_of(order, side), note)
    await ob.tell(session, order, side, "dispute.evidence_requested", extra={"dispute_id": dispute.id})
    await emit(session, order, dispute)


# ------------------------------------------------------------------ deadlines (the job)
async def run_deadlines(session: AsyncSession, now: datetime) -> dict[str, int]:
    counts = {"reminders": 0, "missed": 0, "review": 0, "auto_accepted": 0}
    rows = (
        await session.execute(
            select(Dispute.id, Dispute.order_id).where(Dispute.status.in_(("open", "responded", "proposed")))
        )
    ).all()
    for dispute_id, order_id in rows:
        order = (
            await session.execute(
                select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
            )
        ).scalar_one()
        d = (
            await session.execute(
                select(Dispute)
                .where(Dispute.id == dispute_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        if d.status == "open" and d.response_due_at is not None:
            if now >= d.response_due_at:
                d.status = "under_review"
                await ob.close_tasks(session, order.id, "respond_dispute", ref_id=d.id)
                await event(session, d, "deadline_missed", d.against_company_id)
                await ob.tell(session, order, None, "dispute.review", extra={"dispute_id": d.id})
                await emit(session, order, d)
                counts["missed"] += 1
                continue
            left = working_days_between(now, d.response_due_at)
            for flag, threshold in (("reminded_3", 3), ("reminded_1", 1)):
                if left <= threshold and not getattr(d, flag):
                    setattr(d, flag, True)
                    side = ob.side_of(order, d.against_company_id) or ob.SELLER
                    await ob.tell(session, order, side, "dispute.deadline", extra={"dispute_id": d.id})
                    counts["reminders"] += 1
        elif d.status == "responded" and d.review_due_at is not None and now >= d.review_due_at:
            d.status = "under_review"
            await event(session, d, "review_started", text="no agreement within 3 working days")
            await ob.tell(session, order, None, "dispute.review", extra={"dispute_id": d.id})
            await emit(session, order, d)
            counts["review"] += 1
        elif d.status == "proposed" and d.proposal_due_at is not None and now >= d.proposal_due_at:
            proposal = await latest_proposal(session, d.id)
            if proposal is not None and "rejected" not in (proposal.buyer_decision, proposal.seller_decision):
                # A party that does not answer counts as not objecting.
                proposal.buyer_decision = (
                    "accepted" if proposal.buyer_decision == "pending" else proposal.buyer_decision
                )
                proposal.seller_decision = (
                    "accepted" if proposal.seller_decision == "pending" else proposal.seller_decision
                )
                await event(session, d, "proposal_accepted", text="no answer in 5 working days")
                await resolve(session, order, d, proposal.outcome, amount=proposal.amount, note=proposal.reason)
                counts["auto_accepted"] += 1
    return counts


# ------------------------------------------------------------------ views
def evidence_out(e: DisputeEvidence) -> dict[str, Any]:
    return {
        "id": e.id, "side": e.side, "kind": e.kind, "name": e.name, "mime": e.mime, "note": e.note,
        "created_at": e.created_at,
    }  # fmt: skip


def proposal_out(p: DisputeProposal) -> dict[str, Any]:
    return {
        "id": p.id, "outcome": p.outcome, "amount": money.text(p.amount) if p.amount is not None else None,
        "currency": p.currency, "reason": p.reason, "buyer_decision": p.buyer_decision,
        "seller_decision": p.seller_decision, "decide_by": p.decide_by, "superseded": p.superseded,
        "created_at": p.created_at,
    }  # fmt: skip


def dispute_row(d: Dispute, order: Order, side: str) -> dict[str, Any]:
    return {
        "id": d.id, "number": d.number, "order_id": order.id, "order_number": order.number, "kind": d.kind,
        "status": d.status, "raised_by": ob.side_of(order, d.raised_by_company_id), "my_side": side,
        "preferred_outcome": d.preferred_outcome,
        "amount_affected": money.text(d.amount_affected) if d.amount_affected is not None else None,
        "currency": d.currency, "response_due_at": d.response_due_at, "sent_at": d.sent_at,
        "resolved_at": d.resolved_at, "resolution": d.resolution, "created_at": d.created_at,
    }  # fmt: skip


async def detail(session: AsyncSession, d: Dispute, order: Order, side: str) -> dict[str, Any]:
    events = (
        (await session.execute(select(DisputeEvent).where(DisputeEvent.dispute_id == d.id).order_by(DisputeEvent.id)))
        .scalars()
        .all()
    )
    evidence = (
        (
            await session.execute(
                select(DisputeEvidence).where(DisputeEvidence.dispute_id == d.id).order_by(DisputeEvidence.created_at)
            )
        )
        .scalars()
        .all()
    )
    proposals = (
        (
            await session.execute(
                select(DisputeProposal).where(DisputeProposal.dispute_id == d.id).order_by(DisputeProposal.created_at)
            )
        )
        .scalars()
        .all()
    )
    out = dispute_row(d, order, side)
    out.update(
        {
            "description": d.description,
            "reply_text": d.reply_text,
            "replied_at": d.replied_at,
            "snapshot_sha256": d.snapshot_sha256,
            "events": [
                {
                    "id": e.id,
                    "kind": e.kind,
                    "text": e.text,
                    "at": e.created_at,
                    "actor_side": ob.side_of(order, e.actor_company_id) if e.actor_company_id else None,
                }
                for e in events
            ],
            "evidence": [evidence_out(e) for e in evidence],
            "proposal": proposal_out(next((p for p in reversed(proposals) if not p.superseded), proposals[-1]))
            if proposals
            else None,
            "proposals": [proposal_out(p) for p in proposals],
            "can_reply": d.status == "open" and d.against_company_id == ob.company_of(order, side),
            "note": "A dispute does not replace legal remedies. Saudaro staff never hold or move money.",
        }
    )
    return out


async def paid_total(session: AsyncSession, order_id: str) -> Decimal:
    rows = (
        await session.execute(select(PaymentStep.confirmed_amount).where(PaymentStep.order_id == order_id))
    ).scalars()
    return sum(rows, Decimal(0))

"""Payments in Module 4: the plan, bank instructions, proofs, the seller's decisions and refunds.

Saudaro records; it never holds or moves money. Every function here changes rows only, inside the caller's
transaction, and leaves the audit line and the live event to the caller where a request is involved."""

import contextlib
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import money
from saudaro_api import order_base as ob
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_orders import (
    Order,
    OrderDocument,
    OrderDocumentFile,
    PaymentInstruction,
    PaymentProof,
    PaymentSettings,
    PaymentStep,
    Refund,
    UserReauth,
)
from saudaro_api.payment_details import BankDetails, holder_matches, masked_view, seal, unseal
from saudaro_api.security import FieldCrypto
from saudaro_api.terms import TERMS

REAUTH_MINUTES = 10
PROOF_FACTOR = Decimal("1.5")
DUE_DAYS = {"on_order": 5, "lc": 14, "against_documents": 7, "on_delivery": 7, "after_inspection": 5}
OPEN_STATES = ("due", "partial")
LIVE_STATES = ("due", "proof_sent", "partial", "lc_opened", "on_hold")


def _now() -> datetime:
    return datetime.now(UTC)


# ------------------------------------------------------------------ the plan
async def create_plan(session: AsyncSession, order: Order) -> list[PaymentStep]:
    terms = TERMS[order.payment_terms]
    plan = money.build_plan(order.total, order.currency, list(terms.steps))
    steps: list[PaymentStep] = []
    for item in plan:
        step = PaymentStep(
            order_id=order.id,
            position=int(item["position"]),  # type: ignore[call-overload]
            label=str(item["label"]),
            percent=int(item["percent"]),  # type: ignore[call-overload]
            amount=item["amount"],
            currency=order.currency,
            trigger=str(item["trigger"]),
            reference=f"{order.number}-M{item['position']}",
        )
        session.add(step)
        steps.append(step)
    await session.flush()
    for step in steps:
        if step.trigger in ("on_order", "lc"):
            await _open(session, order, step, _now() + timedelta(days=DUE_DAYS[step.trigger]))
    return steps


async def steps_of(session: AsyncSession, order_id: str) -> list[PaymentStep]:
    return list(
        (
            await session.execute(
                select(PaymentStep)
                .where(PaymentStep.order_id == order_id)
                .order_by(PaymentStep.position)
                .execution_options(populate_existing=True)
            )
        ).scalars()
    )


async def _open(session: AsyncSession, order: Order, step: PaymentStep, due_at: datetime) -> None:
    """locked -> due, with a task and a notice for the buyer. During a dispute it opens on hold."""
    step.unlocked_at = _now()
    step.due_at = due_at
    if order.dispute_open:
        step.status, step.held_from = "on_hold", "due"
        order.payment_on_hold = True
    else:
        step.status = "due"
        await ob.open_task(session, order, ob.BUYER, "pay_milestone", "task.pay_step", ref_id=step.id, due_at=due_at)
        await ob.tell(session, order, ob.BUYER, "payment.due", extra={"step": step.position})
    await session.flush()


async def evaluate_unlocks(session: AsyncSession, order: Order) -> None:
    """Opens every locked step whose trigger has happened. Safe to call any number of times."""
    steps = [s for s in await steps_of(session, order.id) if s.status == "locked"]
    if not steps:
        return
    ms = await ob.milestone_map(session, order.id)
    for step in steps:
        due: datetime | None = None
        if step.trigger == "after_inspection":
            insp, prod = ms["inspection"], ms["production"]
            if insp.status == "done" or (insp.status == "skipped" and prod.status == "done"):
                due = insp.due_at or _now() + timedelta(days=DUE_DAYS["after_inspection"])
        elif step.trigger == "against_documents":
            if await _final_bill_of_lading(session, order.id):
                due = _now() + timedelta(days=DUE_DAYS["against_documents"])
        elif step.trigger == "on_delivery" and ms["delivered"].status == "done":
            due = (order.delivered_at or _now()) + timedelta(days=DUE_DAYS["on_delivery"])
        if due is not None:
            await _open(session, order, step, due)


async def _final_bill_of_lading(session: AsyncSession, order_id: str) -> bool:
    row = (
        await session.execute(
            select(OrderDocumentFile.id)
            .join(OrderDocument, OrderDocument.current_file_id == OrderDocumentFile.id)
            .where(
                OrderDocument.order_id == order_id,
                OrderDocument.code == "bill_of_lading",
                OrderDocumentFile.is_draft.is_(False),
            )
        )
    ).first()
    return row is not None


async def hold_steps(session: AsyncSession, order: Order) -> None:
    for step in await steps_of(session, order.id):
        if step.status in ("due", "proof_sent", "partial"):
            step.held_from, step.status = step.status, "on_hold"
    order.payment_on_hold = True
    await session.flush()


async def release_steps(session: AsyncSession, order: Order) -> None:
    for step in await steps_of(session, order.id):
        if step.status == "on_hold":
            step.status, step.held_from = step.held_from or "due", None
    order.payment_on_hold = False
    await session.flush()


async def cancel_steps(session: AsyncSession, order: Order) -> Decimal:
    """Order cancelled: every open step is cancelled. Returns what was already confirmed (owed back)."""
    paid = Decimal(0)
    for step in await steps_of(session, order.id):
        paid += step.confirmed_amount
        if step.status != "confirmed":
            step.status, step.held_from = "cancelled", None
    order.payment_on_hold = False
    await session.flush()
    return paid


def summary(order: Order, steps: list[PaymentStep]) -> dict[str, Any]:
    confirmed = sum((s.confirmed_amount for s in steps), Decimal(0))
    nxt = next((s for s in steps if s.status in ("due", "partial", "proof_sent", "lc_opened", "on_hold")), None)
    return {
        "total": money.text(order.total),
        "confirmed": money.text(confirmed),
        "currency": order.currency,
        "next_step_id": nxt.id if nxt else None,
        "all_confirmed": all(s.status in ("confirmed", "cancelled") for s in steps) and bool(steps),
    }


# ------------------------------------------------------------------ settings, re-authentication, instructions
async def settings_of(session: AsyncSession, company_id: str, *, create: bool = False) -> PaymentSettings | None:
    row = (
        await session.execute(select(PaymentSettings).where(PaymentSettings.company_id == company_id).with_for_update())
    ).scalar_one_or_none()
    if row is None and create:
        row = PaymentSettings(company_id=company_id)
        session.add(row)
        await session.flush()
    return row


def reauth_required() -> AppError:
    return AppError("REAUTH_REQUIRED", "Confirm your password first.", 403)


async def ensure_reauth(session: AsyncSession, user_id: str, settings: PaymentSettings | None) -> None:
    if settings is None or not settings.require_reauth:
        return
    until = (await session.execute(select(UserReauth.until).where(UserReauth.user_id == user_id))).scalar_one_or_none()
    if until is None or until < _now():
        raise reauth_required()


async def mark_reauth(session: AsyncSession, user_id: str) -> datetime:
    until = _now() + timedelta(minutes=REAUTH_MINUTES)
    await session.execute(
        UserReauth.__table__.delete().where(UserReauth.user_id == user_id)  # type: ignore[attr-defined]
    )
    session.add(UserReauth(user_id=user_id, until=until))
    await session.flush()
    return until


async def legal_name(session: AsyncSession, company_id: str) -> str:
    return str((await session.execute(select(Company.legal_name).where(Company.id == company_id))).scalar_one())


def _check_holder(details: BankDetails, company_name: str) -> None:
    if not holder_matches(details.holder, company_name):
        raise AppError(
            "HOLDER_NAME_MISMATCH",
            "The account holder must be the same as your verified company name.",
            422,
            extra={"field_errors": [{"field": "holder", "message": "Use the exact company name."}]},
        )


def settings_ctx(company_id: str) -> str:
    return f"payment-settings:{company_id}"


def instruction_ctx(order_id: str) -> str:
    return f"payment-instruction:{order_id}"


async def save_settings(
    session: AsyncSession,
    crypto: FieldCrypto,
    member: Member,
    *,
    methods: list[str],
    usual_terms: str | None,
    storage_mode: str,
    require_reauth: bool,
    details: BankDetails | None,
) -> PaymentSettings:
    row = await settings_of(session, member.company_id, create=True)
    assert row is not None  # noqa: S101  # nosec B101 - create=True
    await ensure_reauth(session, member.user_id, row)
    row.methods = methods
    row.usual_terms = usual_terms
    row.storage_mode = storage_mode
    row.require_reauth = require_reauth
    if storage_mode == "per_deal":
        row.details_enc = None  # nothing is kept on the profile in this mode
    elif details is not None:
        _check_holder(details, await legal_name(session, member.company_id))
        row.details_enc = seal(crypto, details, context=settings_ctx(member.company_id))
        row.details_version += 1
        row.details_changed_at = _now()
    row.updated_at = _now()
    await session.flush()
    return row


def settings_view(row: PaymentSettings | None, crypto: FieldCrypto, company_id: str) -> dict[str, Any]:
    if row is None:
        return {
            "methods": [], "usual_terms": None, "storage_mode": "per_deal", "require_reauth": False,
            "show_only_after_deal": True, "change_warning_hours": 48, "details": None, "details_changed_at": None,
        }  # fmt: skip
    details = (
        masked_view(unseal(crypto, row.details_enc, context=settings_ctx(company_id))) if row.details_enc else None
    )
    return {
        "methods": list(row.methods), "usual_terms": row.usual_terms, "storage_mode": row.storage_mode,
        "require_reauth": row.require_reauth, "show_only_after_deal": True,
        "change_warning_hours": row.change_warning_hours, "details": details,
        "details_changed_at": row.details_changed_at,
    }  # fmt: skip


async def live_instruction(session: AsyncSession, order_id: str) -> PaymentInstruction | None:
    return (
        await session.execute(
            select(PaymentInstruction)
            .where(PaymentInstruction.order_id == order_id, PaymentInstruction.superseded_at.is_(None))
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def share_instructions(
    session: AsyncSession,
    crypto: FieldCrypto,
    order: Order,
    member: Member,
    *,
    use_template: bool,
    details: BankDetails | None,
) -> PaymentInstruction:
    settings = await settings_of(session, order.seller_company_id)
    await ensure_reauth(session, member.user_id, settings)
    if use_template:
        if settings is None or settings.details_enc is None:
            raise ob.field_errors([{"field": "use_template", "message": "You have not saved a bank template."}])
        details = BankDetails.model_validate(
            unseal(crypto, settings.details_enc, context=settings_ctx(order.seller_company_id))
        )
    elif details is None:
        raise ob.field_errors([{"field": "details", "message": "Enter the bank details."}])
    _check_holder(details, await legal_name(session, order.seller_company_id))
    live = await live_instruction(session, order.id)
    version = 1
    if live is not None:
        live.superseded_at = _now()
        version = live.version + 1
        await session.flush()
    row = PaymentInstruction(
        order_id=order.id,
        version=version,
        details_enc=seal(crypto, details, context=instruction_ctx(order.id)),
        reference=order.number,
        shared_by=member.user_id,
    )
    session.add(row)
    await session.flush()
    await ob.log(session, order, "payment.details_shared" if version == 1 else "payment.details_changed",
                 side=ob.SELLER, user_id=member.user_id, data={"version": version})  # fmt: skip
    await ob.tell(session, order, ob.BUYER, "payment.details_shared" if version == 1 else "payment.details_changed")
    await ob.emit(session, order, "payment.updated")
    return row


def needs_ack(row: PaymentInstruction | None) -> bool:
    return row is not None and row.version > 1 and row.buyer_ack_at is None


async def acknowledge(session: AsyncSession, order: Order, member: Member) -> None:
    row = await live_instruction(session, order.id)
    if row is None:
        raise ob.conflict("INSTRUCTIONS_NOT_SHARED", "The seller has not shared payment details yet.")
    if row.buyer_ack_at is None:
        row.buyer_ack_at, row.buyer_ack_by = _now(), member.user_id
        await session.flush()
    await ob.log(session, order, "payment.details_ack", side=ob.BUYER, user_id=member.user_id)
    await ob.emit(session, order, "payment.updated")


def instructions_card(
    row: PaymentInstruction | None, crypto: FieldCrypto, order: Order, side: str, warn_hours: int = 48
) -> dict[str, Any]:
    if row is None:
        return {
            "shared": False,
            "details": None,
            "needs_ack": False,
            "changed_recently": False,
            "reference": order.number,
        }
    changed_recently = row.version > 1 and row.shared_at > _now() - timedelta(hours=warn_hours)
    hide = side == ob.BUYER and needs_ack(row)  # a changed account never shows before the buyer confirms
    details = None if hide else masked_view(unseal(crypto, row.details_enc, context=instruction_ctx(order.id)))
    return {
        "shared": True, "version": row.version, "shared_at": row.shared_at, "details": details,
        "needs_ack": side == ob.BUYER and needs_ack(row), "changed_recently": changed_recently,
        "acknowledged": row.buyer_ack_at is not None, "reference": order.number,
    }  # fmt: skip


async def reveal(
    session: AsyncSession, crypto: FieldCrypto, order: Order, side: str, member: Member, field: str
) -> str:
    row = await live_instruction(session, order.id)
    if row is None:
        raise ob.conflict("INSTRUCTIONS_NOT_SHARED", "The seller has not shared payment details yet.")
    if side == ob.BUYER and needs_ack(row):
        raise ob.conflict("ACK_REQUIRED", "Confirm by phone that the bank details changed, then tick the box.")
    if side == ob.SELLER:
        await ensure_reauth(session, member.user_id, await settings_of(session, order.seller_company_id))
    data = unseal(crypto, row.details_enc, context=instruction_ctx(order.id))
    return str(data[field])


# ------------------------------------------------------------------ proofs and decisions
async def _step_for_update(session: AsyncSession, step_id: str) -> PaymentStep:
    step = (
        await session.execute(
            select(PaymentStep)
            .where(PaymentStep.id == ob.uuid_or_404(step_id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if step is None:
        raise ob.not_found()
    return step


async def load_step(session: AsyncSession, step_id: str, company_id: str) -> tuple[Order, str, PaymentStep]:
    """The order is locked first, then the step: the same order everywhere, so two calls cannot deadlock."""
    sid = ob.uuid_or_404(step_id)
    order_id = (await session.execute(select(PaymentStep.order_id).where(PaymentStep.id == sid))).scalar_one_or_none()
    if order_id is None:
        raise ob.not_found()
    order, side = await ob.load_order(session, order_id, company_id, lock=True)
    return order, side, await _step_for_update(session, sid)


async def submit_proof(
    session: AsyncSession,
    order: Order,
    step: PaymentStep,
    member: Member,
    *,
    kind: str,
    amount: Decimal,
    currency: str,
    paid_on: date,
    bank_reference: str | None,
    staged: Any,
) -> tuple[PaymentProof, list[str]]:
    warnings: list[str] = []
    if step.status == "on_hold":
        raise ob.conflict("STEP_ON_HOLD", "This payment is on hold because a dispute is open.")
    if kind == "lc_copy":
        if order.payment_method != "lc" or step.trigger != "lc" or step.status != "due":
            raise ob.conflict("STEP_NOT_DUE", "An L/C copy can only be sent for the L/C step while it is open.")
    elif step.status not in OPEN_STATES:
        raise ob.conflict("STEP_NOT_DUE", "This payment step is not open yet.")
    pending = (
        await session.execute(
            select(PaymentProof.id).where(PaymentProof.milestone_id == step.id, PaymentProof.status == "pending")
        )
    ).first()
    if pending is not None:
        raise ob.conflict("PROOF_PENDING", "A proof is already waiting for the seller.")
    if kind == "transfer":
        live = await live_instruction(session, order.id)
        if live is None:
            raise ob.conflict("INSTRUCTIONS_NOT_SHARED", "The seller has not shared payment details yet.")
        if needs_ack(live):
            raise ob.conflict("ACK_REQUIRED", "Confirm by phone that the bank details changed, then tick the box.")
    if paid_on > _now().date() or paid_on < order.created_at.date():
        raise AppError(
            "PROOF_DATE_INVALID",
            "The payment date cannot be in the future or before the order.",
            422,
            extra={"field_errors": [{"field": "paid_on", "message": "Check the payment date."}]},
        )
    if amount > money.quantize(step.amount * PROOF_FACTOR, step.currency):
        raise ob.field_errors([{"field": "amount", "message": "This is much more than the amount due."}])
    reused = (
        (await session.execute(select(PaymentProof.order_id).where(PaymentProof.file_sha256 == staged.sha256).limit(5)))
        .scalars()
        .all()
    )
    if any(o != order.id for o in reused):
        raise AppError("PROOF_REUSED", "This receipt was already used on another order.", 422)
    if reused:
        warnings.append("The same receipt was used earlier on this order.")
    proof = PaymentProof(
        milestone_id=step.id, order_id=order.id, kind=kind, amount=amount, currency=currency, paid_on=paid_on,
        bank_reference=bank_reference, file_key=staged.key, file_sha256=staged.sha256, file_name=staged.name,
        file_mime=staged.mime, submitted_by=member.user_id,
    )  # fmt: skip
    session.add(proof)
    step.status = "proof_sent"
    await session.flush()
    await ob.close_tasks(session, order.id, "pay_milestone", ref_id=step.id)
    await ob.open_task(session, order, ob.SELLER, "confirm_payment", "task.confirm_payment", ref_id=step.id)
    await ob.log(session, order, "payment.proof_sent", side=ob.BUYER, user_id=member.user_id,
                 data={"step": step.position, "proof_id": proof.id})  # fmt: skip
    await ob.tell(session, order, ob.SELLER, "payment.proof_sent", extra={"step": step.position})
    await ob.emit(session, order, "payment.updated", step_id=step.id)
    return proof, warnings


async def withdraw_proof(
    session: AsyncSession, order: Order, step: PaymentStep, proof: PaymentProof, member: Member
) -> None:
    if proof.status != "pending" or step.status != "proof_sent":
        raise ob.bad_state("Only a proof that is waiting for the seller can be withdrawn.")
    proof.status = "withdrawn"
    step.status = "due" if step.confirmed_amount == 0 else "partial"
    await ob.close_tasks(session, order.id, "confirm_payment", ref_id=step.id)
    await ob.open_task(session, order, ob.BUYER, "pay_milestone", "task.pay_step", ref_id=step.id, due_at=step.due_at)
    await ob.log(session, order, "payment.proof_withdrawn", side=ob.BUYER, user_id=member.user_id,
                 data={"step": step.position})  # fmt: skip
    await ob.emit(session, order, "payment.updated", step_id=step.id)


async def decide_proof(
    session: AsyncSession,
    order: Order,
    step: PaymentStep,
    proof: PaymentProof,
    member: Member,
    *,
    decision: str,
    received_amount: Decimal | None,
    note: str | None,
) -> tuple[PaymentProof, str]:
    """The seller's decision (doc 5.4). Returns the proof and the audit action."""
    if step.status == "on_hold":
        raise ob.conflict("STEP_ON_HOLD", "This payment is on hold because a dispute is open.")
    if proof.status != "pending" or step.status != "proof_sent":
        raise ob.bad_state("This proof has already been decided.")
    proof.decided_by, proof.decided_at, proof.seller_note = member.user_id, _now(), note
    await ob.close_tasks(session, order.id, "confirm_payment", ref_id=step.id)
    if decision == "not_received":
        proof.status = "not_received"
        step.status = "partial" if step.confirmed_amount > 0 else "due"
        await ob.open_task(
            session, order, ob.BUYER, "pay_milestone", "task.pay_step", ref_id=step.id, due_at=step.due_at
        )
        await ob.log(
            session, order, "payment.not_received", side=ob.SELLER, user_id=member.user_id, data={"step": step.position}
        )
        await ob.tell(session, order, ob.BUYER, "payment.not_received", extra={"step": step.position})
        await ob.emit(session, order, "payment.updated", step_id=step.id)
        return proof, "payment.not_received"
    if proof.kind == "lc_copy":
        if decision != "received":
            raise ob.field_errors([{"field": "decision", "message": "An L/C copy is either accepted or not received."}])
        proof.status = "confirmed"
        step.status = "lc_opened"
        await _after_gate(session, order, member)
        await ob.log(
            session, order, "payment.lc_opened", side=ob.SELLER, user_id=member.user_id, data={"step": step.position}
        )
        await ob.tell(session, order, ob.BUYER, "payment.lc_opened", extra={"step": step.position})
        await ob.emit(session, order, "payment.updated", step_id=step.id)
        return proof, "payment.confirmed"
    if decision == "received":
        paid = step.amount - step.confirmed_amount
    else:
        if received_amount is None:
            raise ob.field_errors([{"field": "received_amount", "message": "Enter the amount that arrived."}])
        paid = received_amount
        if paid > money.quantize(step.amount * PROOF_FACTOR, step.currency):
            raise ob.field_errors([{"field": "received_amount", "message": "This is much more than the amount due."}])
    proof.status = "confirmed" if decision == "received" else "different_amount"
    proof.received_amount = paid
    await _apply_paid(session, order, step, member, paid)
    await ob.log(session, order, "payment.confirmed", side=ob.SELLER, user_id=member.user_id,
                 data={"step": step.position, "status": step.status})  # fmt: skip
    await ob.tell(session, order, ob.BUYER, "payment.confirmed" if step.status == "confirmed" else "payment.partial",
                  extra={"step": step.position})  # fmt: skip
    await ob.emit(session, order, "payment.updated", step_id=step.id)
    return proof, "payment.confirmed"


async def _apply_paid(session: AsyncSession, order: Order, step: PaymentStep, member: Member, paid: Decimal) -> None:
    step.confirmed_amount = step.confirmed_amount + paid
    step.confirmed_at, step.confirmed_by = _now(), member.user_id
    if step.confirmed_amount >= step.amount:
        step.status = "confirmed"
        await _after_gate(session, order, member)
    else:
        step.status = "partial"
        await ob.open_task(
            session, order, ob.BUYER, "pay_milestone", "task.pay_rest", ref_id=step.id, due_at=step.due_at
        )
    await session.flush()
    await evaluate_unlocks(session, order)
    steps = await steps_of(session, order.id)
    if steps and all(s.status in ("confirmed", "cancelled") for s in steps):
        from saudaro_api import invoice_flow

        await invoice_flow.order_paid(session, order.id)


async def _after_gate(session: AsyncSession, order: Order, member: Member) -> None:
    """The first advance (or the opened L/C) completes the payment gate milestone."""
    steps = await steps_of(session, order.id)
    first = steps[0]
    gate = (await ob.milestone_map(session, order.id))["payment_gate"]
    if (
        gate.status in ("pending", "current")
        and first.status in ("confirmed", "lc_opened")
        and first.trigger in ("on_order", "lc")
    ):
        await ob.mark_milestone(session, order, "payment_gate", "done", user_id=member.user_id)
        await ob.log(session, order, "order.payment_gate", side=ob.SELLER, user_id=member.user_id)


async def lc_paid(
    session: AsyncSession, order: Order, step: PaymentStep, member: Member, received_amount: Decimal
) -> None:
    if step.status == "on_hold":
        raise ob.conflict("STEP_ON_HOLD", "This payment is on hold because a dispute is open.")
    if step.trigger != "lc" or step.status != "lc_opened":
        raise ob.conflict("STEP_NOT_DUE", "The L/C has not been confirmed as opened.")
    if received_amount > money.quantize(step.amount * PROOF_FACTOR, step.currency):
        raise ob.field_errors([{"field": "received_amount", "message": "This is much more than the amount due."}])
    await _apply_paid(session, order, step, member, received_amount)
    await ob.log(session, order, "payment.confirmed", side=ob.SELLER, user_id=member.user_id,
                 data={"step": step.position, "status": step.status})  # fmt: skip
    await ob.tell(session, order, ob.BUYER, "payment.confirmed", extra={"step": step.position})
    await ob.emit(session, order, "payment.updated", step_id=step.id)


async def proof_for_update(
    session: AsyncSession, proof_id: str, company_id: str
) -> tuple[Order, str, PaymentStep, PaymentProof]:
    pid = ob.uuid_or_404(proof_id)
    row = (await session.execute(select(PaymentProof.milestone_id).where(PaymentProof.id == pid))).scalar_one_or_none()
    if row is None:
        raise ob.not_found()
    order, side, step = await load_step(session, row, company_id)
    proof = (
        await session.execute(
            select(PaymentProof)
            .where(PaymentProof.id == pid)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return order, side, step, proof


def proof_out(p: PaymentProof) -> dict[str, Any]:
    return {
        "id": p.id, "step_id": p.milestone_id, "kind": p.kind, "amount": money.text(p.amount), "currency": p.currency,
        "paid_on": p.paid_on, "bank_reference": p.bank_reference, "status": p.status,
        "received_amount": money.text(p.received_amount) if p.received_amount is not None else None,
        "seller_note": p.seller_note, "file_name": p.file_name, "created_at": p.created_at, "decided_at": p.decided_at,
    }  # fmt: skip


def step_out(s: PaymentStep, proofs: list[PaymentProof]) -> dict[str, Any]:
    return {
        "id": s.id, "position": s.position, "label": s.label, "percent": s.percent, "amount": money.text(s.amount),
        "currency": s.currency, "trigger": s.trigger, "status": s.status, "due_at": s.due_at,
        "confirmed_amount": money.text(s.confirmed_amount), "reference": s.reference,
        "overdue": s.status in ("due", "partial") and s.due_at is not None and s.due_at < _now(),
        "proofs": [proof_out(p) for p in proofs if p.milestone_id == s.id],
    }  # fmt: skip


# ------------------------------------------------------------------ refunds
async def owe_refund(session: AsyncSession, order: Order, amount: Decimal, *, dispute_id: str | None = None) -> Refund:
    row = Refund(order_id=order.id, dispute_id=dispute_id, amount=amount, currency=order.currency)
    session.add(row)
    await session.flush()
    await ob.log(session, order, "refund.owed", data={"refund_id": row.id})
    await ob.tell(session, order, ob.SELLER, "refund.owed")
    await ob.open_task(session, order, ob.SELLER, "send_refund", "task.send_refund", ref_id=row.id)
    await ob.emit(session, order, "payment.updated", refund_id=row.id)
    return row


async def load_refund(session: AsyncSession, refund_id: str, company_id: str) -> tuple[Order, str, Refund]:
    rid = ob.uuid_or_404(refund_id)
    order_id = (await session.execute(select(Refund.order_id).where(Refund.id == rid))).scalar_one_or_none()
    if order_id is None:
        raise ob.not_found()
    order, side = await ob.load_order(session, order_id, company_id, lock=True)
    row = (
        await session.execute(
            select(Refund).where(Refund.id == rid).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()
    return order, side, row


def refund_bad() -> AppError:
    return ob.conflict("REFUND_BAD_STATE", "The refund is not in the right state for this.")


async def refund_sent(
    session: AsyncSession,
    order: Order,
    row: Refund,
    member: Member,
    *,
    sent_on: date,
    bank_reference: str | None,
    staged: Any,
) -> None:
    if row.status not in ("owed", "disputed"):
        raise refund_bad()
    if sent_on > _now().date():
        raise ob.field_errors([{"field": "sent_on", "message": "The date cannot be in the future."}])
    row.status, row.sent_on, row.bank_reference, row.sent_by = "sent", sent_on, bank_reference, member.user_id
    row.proof_file_key = staged.key if staged else None
    row.updated_at = _now()
    await ob.close_tasks(session, order.id, "send_refund", ref_id=row.id)
    await ob.open_task(session, order, ob.BUYER, "confirm_refund", "task.confirm_refund", ref_id=row.id)
    await ob.log(session, order, "refund.sent", side=ob.SELLER, user_id=member.user_id, data={"refund_id": row.id})
    await ob.tell(session, order, ob.BUYER, "refund.sent")
    await ob.emit(session, order, "payment.updated", refund_id=row.id)


async def refund_confirm(session: AsyncSession, order: Order, row: Refund, member: Member) -> None:
    if row.status != "sent":
        raise refund_bad()
    row.status, row.confirmed_at, row.updated_at = "confirmed", _now(), _now()
    await ob.close_tasks(session, order.id, "confirm_refund", ref_id=row.id)
    await ob.log(session, order, "refund.confirmed", side=ob.BUYER, user_id=member.user_id, data={"refund_id": row.id})
    await ob.tell(session, order, ob.SELLER, "refund.confirmed")
    await ob.emit(session, order, "payment.updated", refund_id=row.id)


async def refund_dispute(session: AsyncSession, order: Order, row: Refund, member: Member) -> None:
    if row.status != "sent":
        raise refund_bad()
    row.status, row.updated_at = "disputed", _now()
    await ob.close_tasks(session, order.id, "confirm_refund", ref_id=row.id)
    await ob.open_task(session, order, ob.SELLER, "send_refund", "task.send_refund", ref_id=row.id)
    await ob.log(session, order, "refund.disputed", side=ob.BUYER, user_id=member.user_id, data={"refund_id": row.id})
    await ob.tell(session, order, ob.SELLER, "refund.disputed")
    await ob.emit(session, order, "payment.updated", refund_id=row.id)


def refund_out(r: Refund) -> dict[str, Any]:
    return {
        "id": r.id, "amount": money.text(r.amount), "currency": r.currency, "status": r.status, "sent_on": r.sent_on,
        "bank_reference": r.bank_reference, "confirmed_at": r.confirmed_at, "created_at": r.created_at,
        "dispute_id": r.dispute_id,
    }  # fmt: skip


async def related_party(session: AsyncSession, crypto: FieldCrypto, buyer: str, seller: str) -> bool:
    """Orders between companies that share an owner email domain or a bank account holder skip the passport."""
    free = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com"}

    async def domains(company_id: str) -> set[str]:
        rows = (
            await session.execute(
                select(Profile.email)
                .join(CompanyMember, CompanyMember.user_id == Profile.id)
                .where(
                    CompanyMember.company_id == company_id,
                    CompanyMember.role == "owner",
                    CompanyMember.status == "active",
                )
            )
        ).scalars()
        return {e.split("@", 1)[1].lower() for e in rows if e and "@" in e} - free

    if await domains(buyer) & await domains(seller):
        return True
    holders: dict[str, str] = {}
    for company_id in (buyer, seller):
        blob = (
            await session.execute(select(PaymentSettings.details_enc).where(PaymentSettings.company_id == company_id))
        ).scalar_one_or_none()
        if blob:
            with contextlib.suppress(Exception):  # an unreadable template simply cannot match
                holders[company_id] = str(json.loads(crypto.decrypt(blob, context=settings_ctx(company_id)))["holder"])
    return len(holders) == 2 and holder_matches(holders[buyer], holders[seller])

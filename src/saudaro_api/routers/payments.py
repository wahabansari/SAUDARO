"""Payments: settings, re-authentication, the plan, bank details, proofs, decisions and refunds (doc 6).
Saudaro only records. Responses are `no-store`, and bodies of these routes are never logged."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import desc, select

from saudaro_api import money, order_files, ratelimit
from saudaro_api import order_base as ob
from saudaro_api import payment_core as pc
from saudaro_api.access import throttle_subject
from saudaro_api.auth.provider import InvalidCredentials
from saudaro_api.deps import AnyMember, DbSession, SignedIn, Svc
from saudaro_api.errors import AppError
from saudaro_api.mfa_core import StepUp, log_event
from saudaro_api.models_orders import OrderEvent, PaymentProof, Refund
from saudaro_api.order_core import event_out
from saudaro_api.schemas_orders import (
    DecisionIn,
    InstructionsIn,
    LcPaidIn,
    PaymentSettingsIn,
    ProofIn,
    ReauthIn,
    RefundSentIn,
    RevealIn,
)
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

LINK_SECONDS = 60


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/v1", tags=["payments"], dependencies=[Depends(no_store)])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]


# ------------------------------------------------------------------ settings and re-authentication
@router.get("/payment-settings")
async def get_settings(member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    ob.require_admin(member)
    row = await pc.settings_of(session, member.company_id)
    return pc.settings_view(row, svc.crypto, member.company_id)


@router.put("/payment-settings")
async def put_settings(
    body: PaymentSettingsIn, request: Request, member: AnyMember, session: DbSession, svc: Svc, _step_up: StepUp
) -> dict[str, Any]:
    ob.require_admin(member)
    row = await pc.save_settings(
        session, svc.crypto, member, methods=list(body.methods), usual_terms=body.usual_terms,
        storage_mode=body.storage_mode, require_reauth=body.require_reauth, details=body.details,
    )  # fmt: skip
    await ob.audit(session, request, member, "payment.settings_changed", mode=body.storage_mode)
    await log_event(session, request, member.user_id, "bank_details_changed")
    return pc.settings_view(row, svc.crypto, member.company_id)


@router.post("/me/reauth")
async def reauth(body: ReauthIn, user: SignedIn, session: DbSession, svc: Svc) -> dict[str, Any]:
    """Confirms the password again for 10 minutes. The password is only passed on to the sign-in service."""
    await throttle_subject(svc, ratelimit.REAUTH_TRIES, user.id)
    try:
        await svc.auth.login(user.email or "", body.password)
    except InvalidCredentials:
        raise AppError("REAUTH_REQUIRED", "That password is not correct.", 403) from None
    await ratelimit.clear(session, ratelimit.REAUTH_TRIES, user.id)
    until = await pc.mark_reauth(session, user.id)
    return {"reauth_until": until}


# ------------------------------------------------------------------ the plan and the bank card
@router.get("/orders/{order_id}/payments")
async def payments(order_id: str, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    order, side = await ob.load_order(session, order_id, member.company_id)
    steps = await pc.steps_of(session, order.id)
    proofs = list(
        (
            await session.execute(
                select(PaymentProof).where(PaymentProof.order_id == order.id).order_by(PaymentProof.created_at)
            )
        )
        .scalars()
        .all()
    )
    refunds = list(
        (await session.execute(select(Refund).where(Refund.order_id == order.id).order_by(Refund.created_at)))
        .scalars()
        .all()
    )
    events = (
        (
            await session.execute(
                select(OrderEvent)
                .where(
                    OrderEvent.order_id == order.id,
                    OrderEvent.kind.like("payment.%") | OrderEvent.kind.like("refund.%"),
                )
                .order_by(desc(OrderEvent.id))
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    card = pc.instructions_card(await pc.live_instruction(session, order.id), svc.crypto, order, side)
    return {
        "summary": pc.summary(order, steps),
        "steps": [pc.step_out(s, proofs) for s in steps],
        "instructions": card,
        "refunds": [pc.refund_out(r) for r in refunds],
        "activity": [event_out(e, order) for e in events],
        "my_side": side,
        "payment_on_hold": order.payment_on_hold,
        "payment_terms": order.payment_terms,
        "payment_method": order.payment_method,
    }


@router.post("/orders/{order_id}/payment-instructions", status_code=201)
async def share_instructions(
    order_id: str, body: InstructionsIn, request: Request, member: AnyMember, session: DbSession, svc: Svc,
    key: IdemKey = None,
) -> dict[str, Any]:  # fmt: skip
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        ob.require_side(side, ob.SELLER)
        if order.status in ("completed", "cancelled"):
            raise ob.bad_state()
        row = await pc.share_instructions(
            session, svc.crypto, order, member, use_template=body.use_template, details=body.details
        )
        await ob.audit(session, request, member, "payment.instructions_shared" if row.version == 1 else "payment.instructions_changed",
                       order_id=order.id, version=row.version)  # fmt: skip
        return ob.jsonable(pc.instructions_card(row, svc.crypto, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"pay.instructions:{order_id}", run)


@router.post("/orders/{order_id}/payment-instructions/ack")
async def ack_instructions(
    order_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_admin(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    ob.require_side(side, ob.BUYER)
    await pc.acknowledge(session, order, member)
    await ob.audit(session, request, member, "payment.instructions_acknowledged", order_id=order.id)
    return pc.instructions_card(await pc.live_instruction(session, order.id), svc.crypto, order, side)


@router.post("/orders/{order_id}/payment-instructions/reveal")
async def reveal(
    order_id: str, body: RevealIn, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_admin(member)
    await throttle_subject(svc, ratelimit.PAYMENT_REVEAL, member.user_id)
    order, side = await ob.load_order(session, order_id, member.company_id)
    value = await pc.reveal(session, svc.crypto, order, side, member, body.field)
    await ob.audit(session, request, member, "payment.revealed", order_id=order.id, field=body.field)  # field name only
    return {"field": body.field, "value": value}


# ------------------------------------------------------------------ proofs
@router.post("/payment-steps/{step_id}/proofs", status_code=201)
async def send_proof(
    step_id: str, body: ProofIn, request: Request, member: AnyMember, session: DbSession, svc: Svc, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        await throttle_subject(svc, ratelimit.ORDER_UPLOADS, member.user_id)
        order, side, step = await pc.load_step(session, step_id, member.company_id)
        ob.require_side(side, ob.BUYER)
        if body.currency != step.currency:
            raise ob.field_errors([{"field": "currency", "message": f"Use {step.currency} for this payment."}])
        amount = money.parse_amount(body.amount, step.currency)
        staged = order_files.read_token(svc, body.file_token, member.user_id, "proof")
        try:
            proof, warnings = await pc.submit_proof(
                session, order, step, member, kind=body.kind, amount=amount, currency=body.currency,
                paid_on=body.paid_on, bank_reference=body.bank_reference, staged=staged,
            )  # fmt: skip
        except AppError as exc:
            if exc.code == "PROOF_REUSED":
                await _flag_reuse(svc, request, member, order.id, step.id)
            raise
        await ob.audit(session, request, member, "payment.proof_sent", order_id=order.id, step=step.position)
        return {**pc.proof_out(proof), "warnings": warnings}

    return await ob.once(session, member, key, f"pay.proof:{step_id}", run)


async def _flag_reuse(svc: Svc, request: Request, member: Any, order_id: str, step_id: str) -> None:
    """The refusal rolls the request back, so the flag for staff is written on its own."""
    async with svc.db.sessionmaker() as s, s.begin():
        await ob.audit(s, request, member, "payment.proof_reused", order_id=order_id, step_id=step_id)


@router.delete("/payment-proofs/{proof_id}", status_code=200)
async def withdraw_proof(proof_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    order, side, step, proof = await pc.proof_for_update(session, proof_id, member.company_id)
    ob.require_side(side, ob.BUYER)
    await pc.withdraw_proof(session, order, step, proof, member)
    return pc.proof_out(proof)


@router.post("/payment-proofs/{proof_id}/decision")
async def decide(
    proof_id: str,
    body: DecisionIn,
    request: Request,
    member: AnyMember,
    session: DbSession,
    svc: Svc,
    _step_up: StepUp,
    key: IdemKey = None,
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        await throttle_subject(svc, ratelimit.PAYMENT_DECISIONS, member.company_id)
        order, side, step, proof = await pc.proof_for_update(session, proof_id, member.company_id)
        ob.require_side(side, ob.SELLER)
        received = (
            money.parse_amount(body.received_amount, step.currency, "received_amount") if body.received_amount else None
        )
        if body.decision == "different_amount" and received is None:
            raise ob.field_errors([{"field": "received_amount", "message": "Enter the amount that arrived."}])
        proof, action = await pc.decide_proof(
            session, order, step, proof, member, decision=body.decision, received_amount=received, note=body.note
        )
        await ob.audit(session, request, member, action, order_id=order.id, step=step.position, decision=body.decision)
        return pc.proof_out(proof)

    return await ob.once(session, member, key, f"pay.decision:{proof_id}", run)


@router.post("/payment-steps/{step_id}/lc-paid")
async def lc_paid(
    step_id: str,
    body: LcPaidIn,
    request: Request,
    member: AnyMember,
    session: DbSession,
    svc: Svc,
    _step_up: StepUp,
    key: IdemKey = None,
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        await throttle_subject(svc, ratelimit.PAYMENT_DECISIONS, member.company_id)
        order, side, step = await pc.load_step(session, step_id, member.company_id)
        ob.require_side(side, ob.SELLER)
        amount = money.parse_amount(body.received_amount, step.currency, "received_amount")
        await pc.lc_paid(session, order, step, member, amount)
        await ob.audit(session, request, member, "payment.confirmed", order_id=order.id, step=step.position)
        return pc.step_out(step, [])

    return await ob.once(session, member, key, f"pay.lcpaid:{step_id}", run)


@router.get("/payment-proofs/{proof_id}/link")
async def proof_link(
    proof_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    pid = ob.uuid_or_404(proof_id)
    proof = (await session.execute(select(PaymentProof).where(PaymentProof.id == pid))).scalar_one_or_none()
    if proof is None:
        raise ob.not_found()
    order, _ = await ob.load_order(session, proof.order_id, member.company_id)
    try:
        url = await svc.storage.signed_url(DEAL_BUCKET, proof.file_key, LINK_SECONDS)
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    await ob.audit(session, request, member, "payment.proof_opened", order_id=order.id)
    return {"url": url, "expires_in": LINK_SECONDS}


# ------------------------------------------------------------------ refunds
@router.get("/orders/{order_id}/refunds")
async def refunds(order_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    order, _ = await ob.load_order(session, order_id, member.company_id)
    rows = (
        (await session.execute(select(Refund).where(Refund.order_id == order.id).order_by(Refund.created_at)))
        .scalars()
        .all()
    )
    return {"items": [pc.refund_out(r) for r in rows]}


@router.post("/refunds/{refund_id}/sent")
async def refund_sent(
    refund_id: str,
    body: RefundSentIn,
    request: Request,
    member: AnyMember,
    session: DbSession,
    svc: Svc,
    key: IdemKey = None,
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        order, side, row = await pc.load_refund(session, refund_id, member.company_id)
        ob.require_side(side, ob.SELLER)
        staged = order_files.read_token(svc, body.file_token, member.user_id, "refund") if body.file_token else None
        await pc.refund_sent(
            session, order, row, member, sent_on=body.sent_on, bank_reference=body.bank_reference, staged=staged
        )
        await ob.audit(session, request, member, "refund.sent", order_id=order.id, refund_id=row.id)
        return pc.refund_out(row)

    return await ob.once(session, member, key, f"refund.sent:{refund_id}", run)


@router.post("/refunds/{refund_id}/confirm")
async def refund_confirm(
    refund_id: str, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        order, side, row = await pc.load_refund(session, refund_id, member.company_id)
        ob.require_side(side, ob.BUYER)
        await pc.refund_confirm(session, order, row, member)
        await ob.audit(session, request, member, "refund.confirmed", order_id=order.id, refund_id=row.id)
        return pc.refund_out(row)

    return await ob.once(session, member, key, f"refund.confirm:{refund_id}", run)


@router.post("/refunds/{refund_id}/dispute")
async def refund_dispute(refund_id: str, request: Request, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_admin(member)
    order, side, row = await pc.load_refund(session, refund_id, member.company_id)
    ob.require_side(side, ob.BUYER)
    await pc.refund_dispute(session, order, row, member)
    await ob.audit(session, request, member, "refund.disputed", order_id=order.id, refund_id=row.id)
    return pc.refund_out(row)

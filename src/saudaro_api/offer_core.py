"""Offers and deals (doc section 5): send, counter, withdraw, accept. Every function here runs inside the caller's
transaction with the thread row already locked, so two people acting at once cannot both win."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.chat_core import (
    add_message,
    block_state,
    both,
    offer_event,
    offer_hash,
    offer_line,
    other_of,
    pending_offer,
    system_message,
    total_of,
)
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models_chat import Deal, IdempotencyKey, Offer, Outbox, Thread
from saudaro_api.models_m2 import Product
from saudaro_api.models_m3 import Quotation, Rfq
from saudaro_api.notify import notify
from saudaro_api.rfq_core import add_event, field_errors
from saudaro_api.schemas_chat import OfferIn

IDEMPOTENCY_HOURS = 24


# ------------------------------------------------------------------ idempotency
def parse_key(raw: str | None, *, required: bool) -> str | None:
    if raw is None:
        if required:
            raise field_errors([{"field": "Idempotency-Key", "message": "Send an Idempotency-Key header (a UUID)."}])
        return None
    try:
        return str(uuid.UUID(raw))
    except ValueError:
        raise field_errors([{"field": "Idempotency-Key", "message": "The key must be a UUID."}]) from None


async def stored_answer(session: AsyncSession, user_id: str, key: str, route: str) -> dict[str, Any] | None:
    """The first answer for this key within 24 hours, or None. A key reused on another route is refused."""
    row = (
        await session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
                IdempotencyKey.created_at > func.now() - timedelta(hours=IDEMPOTENCY_HOURS),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.route != route:
        raise field_errors([{"field": "Idempotency-Key", "message": "This key was used for another request."}])
    return dict(row.response)


async def remember_answer(
    session: AsyncSession, user_id: str, key: str, route: str, status: int, body: dict[str, Any]
) -> None:
    session.add(IdempotencyKey(user_id=user_id, key=key, route=route, status_code=status, response=body))
    await session.flush()


# ------------------------------------------------------------------ threads from quotations
async def get_or_create_thread(
    session: AsyncSession,
    *,
    buyer: str,
    seller: str,
    kind: str,
    rfq_id: str | None = None,
    product_id: str | None = None,
    quotation_id: str | None = None,
) -> tuple[Thread, bool]:
    """The one thread for this buyer, seller and RFQ (or product). The unique index settles a race."""

    def find() -> Any:
        query = select(Thread).where(Thread.buyer_company_id == buyer, Thread.seller_company_id == seller)
        if rfq_id:
            return query.where(Thread.rfq_id == rfq_id)
        return query.where(Thread.rfq_id.is_(None), Thread.product_id == product_id)

    existing = (await session.execute(find())).scalar_one_or_none()
    if existing:
        return existing, False
    thread = Thread(
        kind=kind,
        rfq_id=rfq_id,
        product_id=product_id,
        quotation_id=quotation_id,
        buyer_company_id=buyer,
        seller_company_id=seller,
    )
    try:
        async with session.begin_nested():
            session.add(thread)
            await session.flush()
    except IntegrityError:
        found = (await session.execute(find())).scalar_one()
        return found, False
    await session.refresh(thread)
    return thread, True


async def _new_offer(
    session: AsyncSession,
    thread: Thread,
    *,
    from_company: str,
    user_id: str,
    price: Decimal,
    currency: str,
    qty: Decimal,
    unit: str,
    incoterm: str,
    port: str | None,
    payment_terms: str | None,
    lead_time_days: int | None,
    valid_until: Any,
    note: str | None,
    parent: str | None = None,
    quotation_id: str | None = None,
) -> Offer:
    offer = Offer(
        thread_id=thread.id,
        from_company_id=from_company,
        created_by=user_id,
        parent_offer_id=parent,
        quotation_id=quotation_id,
        price=price,
        currency=currency,
        qty=qty,
        unit=unit,
        incoterm=incoterm,
        port=port,
        payment_terms=payment_terms,
        lead_time_days=lead_time_days,
        valid_until=valid_until,
        note=note,
    )
    session.add(offer)
    await session.flush()
    await session.refresh(offer)
    await add_message(
        session, thread, type="offer", sender_user_id=user_id, sender_company_id=from_company, offer_id=offer.id
    )
    await offer_event(session, thread, offer)
    return offer


async def quote_offer(session: AsyncSession, thread: Thread, quote: Quotation, user_id: str, *, revised: bool) -> None:
    """A quotation makes (or replaces) the seller's first offer in its thread."""
    pending = await pending_offer(session, thread.id)
    if pending is not None:
        if pending.from_company_id != quote.seller_company_id:
            return  # the buyer's counter is waiting; the seller answers it in the chat
        pending.status = "withdrawn"
        await session.flush()
        await offer_event(session, thread, pending)
    await system_message(session, thread, "Quotation revised" if revised else "Quotation sent")
    await _new_offer(
        session,
        thread,
        from_company=quote.seller_company_id,
        user_id=user_id,
        price=quote.price,
        currency=quote.currency,
        qty=quote.qty_available,
        unit=quote.unit,
        incoterm=quote.incoterm,
        port=quote.port,
        payment_terms=quote.payment_terms,
        lead_time_days=quote.lead_time_days,
        valid_until=quote.valid_until,
        note=quote.note[:500] if quote.note else None,
        quotation_id=quote.id,
    )


async def withdraw_quote_offer(session: AsyncSession, thread: Thread, quote: Quotation) -> None:
    pending = await pending_offer(session, thread.id)
    if pending is not None and pending.from_company_id == quote.seller_company_id:
        pending.status = "withdrawn"
        await session.flush()
        await offer_event(session, thread, pending)
    await system_message(session, thread, "Quotation withdrawn")


# ------------------------------------------------------------------ send and counter
async def send_offer(session: AsyncSession, thread: Thread, member: Member, body: OfferIn) -> Offer:
    mine, theirs = await block_state(session, member.company_id, other_of(thread, member.company_id))
    if mine or theirs:
        raise AppError("BLOCKED", "You cannot contact this company.", 403)
    if thread.status == "closed":
        raise AppError("THREAD_CLOSED", "This conversation is closed.", 409)
    now = (await session.execute(select(func.now()))).scalar_one()
    pending = await pending_offer(session, thread.id)
    parent: str | None = None
    if pending is not None and pending.valid_until <= now:
        pending.status = "expired"
        await session.flush()
        await offer_event(session, thread, pending)
        await system_message(session, thread, "Offer expired")
        pending = None
    if pending is not None:
        if pending.from_company_id == member.company_id:
            raise AppError("OFFER_PENDING_OWN", "You already have an offer waiting for an answer.", 409)
        if body.currency != pending.currency or body.unit != pending.unit:
            raise field_errors(
                [
                    {
                        "field": "currency" if body.currency != pending.currency else "unit",
                        "message": "A counter keeps the currency and unit.",
                    }
                ]
            )
        pending.status = "countered"
        parent = pending.id
        await session.flush()
        await offer_event(session, thread, pending)
    offer = await _new_offer(
        session,
        thread,
        from_company=member.company_id,
        user_id=member.user_id,
        price=body.price,
        currency=body.currency,
        qty=body.qty,
        unit=body.unit,
        incoterm=body.incoterm,
        port=body.port,
        payment_terms=body.payment_terms,
        lead_time_days=body.lead_time_days,
        valid_until=now + timedelta(hours=body.valid_hours),
        note=body.note,
        parent=parent,
    )
    await notify(
        session,
        [other_of(thread, member.company_id)],
        "offer.received",
        {"thread_id": thread.id, "offer_id": offer.id},
        actor=member.company_id,
    )
    return offer


async def withdraw_offer(session: AsyncSession, thread: Thread, member: Member, offer: Offer) -> Offer:
    if offer.from_company_id != member.company_id:
        raise AppError("FORBIDDEN", "Only the company that sent the offer can withdraw it.", 403)
    if offer.status != "pending":
        raise AppError("OFFER_CHANGED", "This offer is no longer waiting for an answer.", 409)
    offer.status = "withdrawn"
    await session.flush()
    await offer_event(session, thread, offer)
    await system_message(session, thread, "Offer withdrawn")
    return offer


# ------------------------------------------------------------------ accept
async def _deal_title(session: AsyncSession, thread: Thread) -> str | None:
    if thread.rfq_id:
        return (await session.execute(select(Rfq.product_name).where(Rfq.id == thread.rfq_id))).scalar_one_or_none()
    if thread.product_id:
        return (
            await session.execute(select(Product.title).where(Product.id == thread.product_id))
        ).scalar_one_or_none()
    return None


async def accept_offer(session: AsyncSession, thread: Thread, member: Member, offer: Offer, seen_hash: str) -> Deal:
    """Everything or nothing: offer, deal, thread, quotation, RFQ, system line, notices and the outbox row."""
    if offer.from_company_id == member.company_id:
        raise AppError("NOT_RECEIVER", "Only the other company can accept this offer.", 403)
    if offer.status == "accepted":
        return (
            await session.execute(select(Deal).where(Deal.thread_id == thread.id))
        ).scalar_one()  # a second accept with the same offer returns the same deal
    if offer.status in ("countered", "withdrawn"):
        raise AppError("OFFER_CHANGED", "This offer was changed. Review the new one.", 409)
    now = (await session.execute(select(func.now()))).scalar_one()
    if offer.status == "expired" or offer.valid_until <= now:
        raise AppError("OFFER_EXPIRED", "This offer has expired.", 409)
    if offer_hash(offer) != seen_hash:
        raise AppError("OFFER_CHANGED", "This offer is not what you saw. Review it again.", 409)
    offer.status = "accepted"
    await session.flush()
    total = total_of(offer.price, offer.qty)
    existing = (await session.execute(select(Deal).where(Deal.thread_id == thread.id))).scalar_one_or_none()
    deal: Deal
    if existing is None:
        deal = Deal(
            thread_id=thread.id,
            rfq_id=thread.rfq_id,
            quotation_id=thread.quotation_id,
            offer_id=offer.id,
            buyer_company_id=thread.buyer_company_id,
            seller_company_id=thread.seller_company_id,
            product_title=await _deal_title(session, thread),
            qty=offer.qty,
            unit=offer.unit,
            price=offer.price,
            currency=offer.currency,
            incoterm=offer.incoterm,
            port=offer.port,
            payment_terms=offer.payment_terms,
            lead_time_days=offer.lead_time_days,
            total=total,
        )
        session.add(deal)
        await session.flush()
        await session.refresh(deal)
        session.add(Outbox(kind="deal.agreed", payload={"deal_id": deal.id, "thread_id": thread.id}))
    else:
        deal = existing
        if deal.status == "agreed":
            # A later accepted offer updates the same deal until Module 4 hands it over; after that the terms are locked.
            deal.offer_id = offer.id
            deal.qty, deal.unit, deal.price, deal.currency = offer.qty, offer.unit, offer.price, offer.currency
            deal.incoterm, deal.port, deal.payment_terms = offer.incoterm, offer.port, offer.payment_terms
            deal.lead_time_days, deal.total = offer.lead_time_days, total
    thread.status = "deal"
    thread.deal_id = deal.id
    if thread.quotation_id:
        await session.execute(
            update(Quotation)
            .where(Quotation.id == thread.quotation_id, Quotation.status.in_(("sent", "revised")))
            .values(status="accepted")
        )
    if thread.rfq_id:
        won = await session.execute(
            update(Rfq)
            .where(Rfq.id == thread.rfq_id, Rfq.status == "open")
            .values(status="awarded", closed_at=func.now(), awarded_quote_id=thread.quotation_id)
            .returning(Rfq.id)
        )
        if won.first() is not None:
            await add_event(session, thread.rfq_id, "awarded", thread.seller_company_id, {"deal_id": deal.id})
    await session.flush()
    await system_message(session, thread, f"Offer accepted: {offer_line(offer)}")
    await offer_event(session, thread, offer)
    await notify(
        session, both(thread), "offer.accepted", {"thread_id": thread.id, "deal_id": deal.id, "offer_id": offer.id}
    )
    return deal

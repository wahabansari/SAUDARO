"""Offers, deals and the negotiations summary (doc sections 5 and 6)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import or_, select

from saudaro_api.chat_core import (
    SENDER_ROLES,
    company_mini,
    deal_out,
    load_thread,
    offer_out,
    other_of,
    pending_offer,
)
from saudaro_api.deps import AnyMember, DbSession, Member, OwnerOrAdmin, require_role
from saudaro_api.models_chat import Deal, Offer, Thread
from saudaro_api.models_m2 import Product
from saudaro_api.models_m3 import Rfq
from saudaro_api.offer_core import (
    accept_offer,
    parse_key,
    remember_answer,
    send_offer,
    stored_answer,
    withdraw_offer,
)
from saudaro_api.rfq_core import audit_as, not_found, uuid_or_404
from saudaro_api.schemas_chat import (
    AcceptIn,
    BestOffer,
    DealOut,
    NegotiationRow,
    Negotiations,
    OfferIn,
    OfferOut,
)

router = APIRouter(prefix="/v1", tags=["offers"])
Sender = Annotated[Member, Depends(require_role(*SENDER_ROLES))]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]


@router.post("/threads/{thread_id}/offers", response_model=OfferOut, status_code=201)
async def post_offer(
    thread_id: str,
    body: OfferIn,
    request: Request,
    response: Response,
    member: Sender,
    session: DbSession,
    key: IdemKey = None,
) -> OfferOut:
    """A new offer, or a counter when the other company's offer is waiting."""
    idem = parse_key(key, required=False)
    route = "offer.send"
    if idem and (hit := await stored_answer(session, member.user_id, idem, route)) is not None:
        response.status_code = 200
        return OfferOut.model_validate(hit)
    thread = await load_thread(session, member.company_id, thread_id, lock=True)
    offer = await send_offer(session, thread, member, body)
    await audit_as(session, request, member, "offer.sent", {"thread_id": thread.id, "offer_id": offer.id})
    out = offer_out(offer, member.company_id)
    if idem:
        await remember_answer(session, member.user_id, idem, route, 201, out.model_dump(mode="json"))
    return out


@router.get("/threads/{thread_id}/offers", response_model=list[OfferOut])
async def price_history(thread_id: str, member: AnyMember, session: DbSession) -> list[OfferOut]:
    thread = await load_thread(session, member.company_id, thread_id)
    rows = (
        await session.execute(select(Offer).where(Offer.thread_id == thread.id).order_by(Offer.created_at, Offer.id))
    ).scalars()
    return [offer_out(o, member.company_id) for o in rows]


async def _offer_in_thread(
    session: DbSession, member: Member, offer_id: str, *, lock: bool = True
) -> tuple[Thread, Offer]:
    oid = uuid_or_404(offer_id)
    thread_id = (await session.execute(select(Offer.thread_id).where(Offer.id == oid))).scalar_one_or_none()
    if thread_id is None:
        raise not_found()
    thread = await load_thread(session, member.company_id, thread_id, lock=lock)
    # Read again after the thread lock, so the status is the latest one.
    offer = (
        await session.execute(select(Offer).where(Offer.id == oid).execution_options(populate_existing=True))
    ).scalar_one()
    return thread, offer


@router.post("/offers/{offer_id}/accept", response_model=DealOut)
async def accept(
    offer_id: str, body: AcceptIn, request: Request, member: OwnerOrAdmin, session: DbSession, key: IdemKey = None
) -> DealOut:
    idem = parse_key(key, required=True) or ""
    route = f"offer.accept:{offer_id}"
    if (hit := await stored_answer(session, member.user_id, idem, route)) is not None:
        return DealOut.model_validate(hit)
    thread, offer = await _offer_in_thread(session, member, offer_id)
    deal = await accept_offer(session, thread, member, offer, body.offer_hash)
    await audit_as(
        session, request, member, "offer.accepted", {"thread_id": thread.id, "offer_id": offer.id, "deal_id": deal.id}
    )
    out = deal_out(
        deal, await company_mini(session, deal.buyer_company_id), await company_mini(session, deal.seller_company_id)
    )
    await remember_answer(session, member.user_id, idem, route, 200, out.model_dump(mode="json"))
    return out


@router.post("/offers/{offer_id}/withdraw", response_model=OfferOut)
async def withdraw(offer_id: str, request: Request, member: Sender, session: DbSession) -> OfferOut:
    thread, offer = await _offer_in_thread(session, member, offer_id)
    offer = await withdraw_offer(session, thread, member, offer)
    await audit_as(session, request, member, "offer.withdrawn", {"thread_id": thread.id, "offer_id": offer.id})
    return offer_out(offer, member.company_id)


@router.get("/deals/{deal_id}", response_model=DealOut)
async def get_deal(deal_id: str, member: AnyMember, session: DbSession) -> DealOut:
    deal = (
        await session.execute(
            select(Deal).where(
                Deal.id == uuid_or_404(deal_id),
                or_(Deal.buyer_company_id == member.company_id, Deal.seller_company_id == member.company_id),
            )
        )
    ).scalar_one_or_none()
    if deal is None:
        raise not_found()
    return deal_out(
        deal, await company_mini(session, deal.buyer_company_id), await company_mini(session, deal.seller_company_id)
    )


@router.get("/negotiations", response_model=Negotiations)
async def negotiations(member: AnyMember, session: DbSession) -> Negotiations:
    """Active negotiations: threads with an offer waiting or a deal, the best offer per product and the table rows."""
    me = member.company_id
    threads = (
        (
            await session.execute(
                select(Thread)
                .where(or_(Thread.buyer_company_id == me, Thread.seller_company_id == me), Thread.status != "closed")
                .order_by(Thread.updated_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    rows: list[NegotiationRow] = []
    best: dict[str, BestOffer] = {}
    for t in threads:
        pending = await pending_offer(session, t.id)
        last = (
            pending
            or (
                await session.execute(
                    select(Offer).where(Offer.thread_id == t.id).order_by(Offer.created_at.desc()).limit(1)
                )
            ).scalar_one_or_none()
        )
        if last is None and t.status != "deal":
            continue
        rfq = await session.get(Rfq, t.rfq_id) if t.rfq_id else None
        title = rfq.product_name if rfq else (await session.get(Product, t.product_id)).title if t.product_id else None  # type: ignore[union-attr]
        other = await company_mini(session, other_of(t, me))
        rows.append(
            NegotiationRow(
                thread_id=t.id,
                other=other,
                subject=title,
                rfq_number=rfq.number if rfq else None,
                status="deal" if t.status == "deal" else "pending" if pending else last.status if last else "open",
                awaiting_you=bool(pending and pending.from_company_id != me),
                last_price=last.price if last else None,
                currency=last.currency if last else None,
                qty=last.qty if last else None,
                unit=last.unit if last else None,
                valid_until=pending.valid_until if pending else None,
                updated_at=t.updated_at,
            )
        )
        if pending and title and (me == t.buyer_company_id):
            key = f"{title}|{pending.currency}|{pending.unit}"
            if key not in best or pending.price < best[key].price:
                best[key] = BestOffer(
                    subject=title,
                    price=pending.price,
                    currency=pending.currency,
                    unit=pending.unit,
                    other_name=other.name,
                    thread_id=t.id,
                )
    return Negotiations(
        active=sum(1 for r in rows if r.status == "pending"),
        awaiting_you=sum(1 for r in rows if r.awaiting_you),
        deals=sum(1 for r in rows if r.status == "deal"),
        best=list(best.values()),
        items=rows,
    )

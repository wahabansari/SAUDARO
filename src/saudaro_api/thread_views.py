"""Read models for the thread list and the thread header (batched, so a page of 20 threads is a handful of queries)."""

from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.chat_core import (
    company_mini,
    deal_out,
    offer_out,
    other_last_read,
    other_of,
    side_of,
)
from saudaro_api.deps import Member
from saudaro_api.models_chat import Block, Deal, Message, Offer, Thread, ThreadAttachment, ThreadMember
from saudaro_api.models_m2 import Product
from saudaro_api.models_m3 import Rfq
from saudaro_api.schemas_chat import (
    FileOut,
    LastMessage,
    PendingOffer,
    ThreadDetail,
    ThreadOut,
)

ONLINE_SECONDS = 120


def _preview(m: Message, offer: Offer | None, file: ThreadAttachment | None) -> str | None:
    if m.hidden_at:
        return "Message removed"
    if m.type == "offer" and offer:
        return f"Offer: {offer.currency} {Decimal(offer.price):,.2f} / {offer.unit}"
    if m.type == "file":
        return f"File: {file.name}" if file and file.name else "File"
    if m.type == "sample":
        return "Sample request"
    return (m.body or "")[:120]


async def unread_by_thread(
    session: AsyncSession, user_id: str, company_id: str, thread_ids: list[str]
) -> dict[str, int]:
    if not thread_ids:
        return {}
    rows = await session.execute(
        select(Message.thread_id, func.count())
        .outerjoin(ThreadMember, and_(ThreadMember.thread_id == Message.thread_id, ThreadMember.user_id == user_id))
        .where(
            Message.thread_id.in_(thread_ids),
            Message.sender_company_id.is_not(None),
            Message.sender_company_id != company_id,
            Message.hidden_at.is_(None),
            Message.id > func.coalesce(ThreadMember.last_read_message_id, 0),
        )
        .group_by(Message.thread_id)
    )
    return {t: int(n) for t, n in rows.all()}


async def thread_cards(session: AsyncSession, member: Member, threads: list[Thread]) -> list[ThreadOut]:
    if not threads:
        return []
    me = member.company_id
    ids = [t.id for t in threads]
    minis = {c: await company_mini(session, c) for c in {other_of(t, me) for t in threads}}
    last_ids = [t.last_message_id for t in threads if t.last_message_id]
    last = (
        {m.id: m for m in (await session.execute(select(Message).where(Message.id.in_(last_ids)))).scalars()}
        if last_ids
        else {}
    )
    offer_ids = [m.offer_id for m in last.values() if m.offer_id]
    file_ids = [m.attachment_id for m in last.values() if m.attachment_id]
    offers = (
        {o.id: o for o in (await session.execute(select(Offer).where(Offer.id.in_(offer_ids)))).scalars()}
        if offer_ids
        else {}
    )
    files = (
        {
            f.id: f
            for f in (
                await session.execute(select(ThreadAttachment).where(ThreadAttachment.id.in_(file_ids)))
            ).scalars()
        }
        if file_ids
        else {}
    )
    pend = {
        o.thread_id: o
        for o in (
            await session.execute(select(Offer).where(Offer.thread_id.in_(ids), Offer.status == "pending"))
        ).scalars()
    }
    unread = await unread_by_thread(session, member.user_id, me, ids)
    muted = {
        tm.thread_id: tm.muted
        for tm in (
            await session.execute(
                select(ThreadMember).where(ThreadMember.user_id == member.user_id, ThreadMember.thread_id.in_(ids))
            )
        ).scalars()
    }
    rfq_ids = [t.rfq_id for t in threads if t.rfq_id]
    rfqs = (
        {
            r.id: r
            for r in (
                await session.execute(select(Rfq.id, Rfq.number, Rfq.product_name).where(Rfq.id.in_(rfq_ids)))
            ).all()
        }
        if rfq_ids
        else {}
    )
    product_ids = [t.product_id for t in threads if t.product_id]
    titles = (
        dict((await session.execute(select(Product.id, Product.title).where(Product.id.in_(product_ids)))).all())
        if product_ids
        else {}
    )
    blocks = (
        await session.execute(
            select(Block.blocker_company_id, Block.blocked_company_id).where(
                or_(Block.blocker_company_id == me, Block.blocked_company_id == me)
            )
        )
    ).all()
    i_blocked = {b for a, b in blocks if a == me}
    blocked_me = {a for a, b in blocks if b == me}
    out: list[ThreadOut] = []
    for t in threads:
        other = other_of(t, me)
        m = last.get(t.last_message_id) if t.last_message_id else None
        p = pend.get(t.id)
        rfq = rfqs.get(t.rfq_id) if t.rfq_id else None
        out.append(
            ThreadOut(
                id=t.id,
                kind=t.kind,
                status=t.status,
                rfq_id=t.rfq_id,
                rfq_number=rfq.number if rfq else None,
                subject=rfq.product_name if rfq else (titles.get(t.product_id) if t.product_id else None),
                other=minis[other],
                i_am=side_of(t, me),
                last_message=(
                    LastMessage(
                        preview=_preview(
                            m,
                            offers.get(m.offer_id) if m.offer_id else None,
                            files.get(m.attachment_id) if m.attachment_id else None,
                        ),
                        type=m.type,
                        at=m.created_at,
                        from_me=None if m.sender_company_id is None else m.sender_company_id == me,
                    )
                    if m
                    else None
                ),
                unread=unread.get(t.id, 0),
                muted=muted.get(t.id, False),
                pending_offer=(
                    PendingOffer(
                        id=p.id,
                        from_me=p.from_company_id == me,
                        price=p.price,
                        currency=p.currency,
                        qty=p.qty,
                        unit=p.unit,
                        valid_until=p.valid_until,
                    )
                    if p
                    else None
                ),
                deal_id=t.deal_id,
                blocked_by_me=other in i_blocked,
                blocked_me=other in blocked_me,
            )
        )
    return out


async def thread_detail(session: AsyncSession, member: Member, thread: Thread) -> ThreadDetail:
    me = member.company_id
    card = (await thread_cards(session, member, [thread]))[0]
    other = other_of(thread, me)
    seen = (
        await session.execute(
            select(func.max(ThreadMember.last_seen_at)).where(
                ThreadMember.thread_id == thread.id,
                ThreadMember.company_id == other,
                ThreadMember.last_seen_at > func.now() - func.make_interval(0, 0, 0, 0, 0, 0, ONLINE_SECONDS),
            )
        )
    ).scalar_one()
    history = (
        (await session.execute(select(Offer).where(Offer.thread_id == thread.id).order_by(Offer.created_at, Offer.id)))
        .scalars()
        .all()
    )
    files = (
        (
            await session.execute(
                select(ThreadAttachment)
                .where(ThreadAttachment.thread_id == thread.id)
                .order_by(ThreadAttachment.created_at)
            )
        )
        .scalars()
        .all()
    )
    deal = await session.get(Deal, thread.deal_id) if thread.deal_id else None
    rfq = await session.get(Rfq, thread.rfq_id) if thread.rfq_id else None
    return ThreadDetail(
        **card.model_dump(),
        other_online=seen is not None,
        other_last_read_id=await other_last_read(session, thread, me),
        deal=deal_out(
            deal,
            await company_mini(session, deal.buyer_company_id),
            await company_mini(session, deal.seller_company_id),
        )
        if deal
        else None,
        price_history=[offer_out(o, me) for o in history],
        files=[FileOut(id=f.id, name=f.name, mime=f.mime, size_bytes=f.size_bytes) for f in files],
        rfq_product=rfq.product_name if rfq else None,
        rfq_quantity=rfq.quantity if rfq else None,
        rfq_unit=rfq.unit if rfq else None,
    )

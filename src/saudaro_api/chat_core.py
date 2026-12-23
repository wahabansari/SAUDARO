"""Shared rules for threads, messages and offers (doc section 5). Every thread route goes through `load_thread`,
so another company's id is a plain 404, and every change to a thread goes through `add_message` or `thread_event`."""

import hashlib
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_chat import (
    Block,
    Deal,
    Message,
    Offer,
    SampleRequest,
    Thread,
    ThreadAttachment,
    ThreadMember,
)
from saudaro_api.models_m2 import Product, StoreProfile
from saudaro_api.realtime import thread_event
from saudaro_api.rfq_core import not_found, uuid_or_404
from saudaro_api.schemas_chat import (
    CompanyMini,
    DealOut,
    FileOut,
    MessageOut,
    OfferOut,
    SampleBrief,
)

Side = Literal["buyer", "seller"]
SENDER_ROLES = ("owner", "admin", "sales")
MONEY = Decimal("0.01")
DELETE_WINDOW_SECONDS = 300


def total_of(price: Decimal, qty: Decimal) -> Decimal:
    return (price * qty).quantize(MONEY, rounding=ROUND_HALF_UP)


def side_of(thread: Thread, company_id: str) -> Side:
    return "buyer" if thread.buyer_company_id == company_id else "seller"


def other_of(thread: Thread, company_id: str) -> str:
    return thread.seller_company_id if thread.buyer_company_id == company_id else thread.buyer_company_id


def both(thread: Thread) -> list[str]:
    return [thread.buyer_company_id, thread.seller_company_id]


async def load_thread(session: AsyncSession, company_id: str, thread_id: str, *, lock: bool = False) -> Thread:
    """The thread, only for a member company. Anything else, including a company that quoted on the same RFQ, is 404."""
    query = select(Thread).where(
        Thread.id == uuid_or_404(thread_id),
        or_(Thread.buyer_company_id == company_id, Thread.seller_company_id == company_id),
    )
    row = (await session.execute(query.with_for_update() if lock else query)).scalar_one_or_none()
    if row is None:
        raise not_found()
    return row


async def block_state(session: AsyncSession, mine: str, theirs: str) -> tuple[bool, bool]:
    """(I blocked them, they blocked me)."""
    rows = (
        await session.execute(
            select(Block.blocker_company_id).where(
                or_(
                    and_(Block.blocker_company_id == mine, Block.blocked_company_id == theirs),
                    and_(Block.blocker_company_id == theirs, Block.blocked_company_id == mine),
                )
            )
        )
    ).scalars()
    found = set(rows)
    return mine in found, theirs in found


async def refuse_if_blocked(session: AsyncSession, a: str, b: str) -> None:
    if any(await block_state(session, a, b)):
        raise AppError("BLOCKED", "You cannot contact this company.", 403)


async def ensure_member(session: AsyncSession, thread_id: str, user_id: str, company_id: str) -> ThreadMember:
    row = await session.get(ThreadMember, (thread_id, user_id))
    if row is None:
        row = ThreadMember(thread_id=thread_id, user_id=user_id, company_id=company_id, last_seen_at=func.now())
        session.add(row)
        await session.flush()
    return row


async def company_mini(session: AsyncSession, company_id: str) -> CompanyMini:
    store = (
        await session.execute(
            select(StoreProfile.slug, StoreProfile.display_name, StoreProfile.city, StoreProfile.country).where(
                StoreProfile.company_id == company_id, StoreProfile.status == "published"
            )
        )
    ).first()
    company = (
        await session.execute(
            select(Company.legal_name, Company.country, Company.verification_level).where(Company.id == company_id)
        )
    ).first()
    if company is None:
        return CompanyMini(id=company_id, name="Company")
    if store:
        return CompanyMini(
            id=company_id,
            name=store.display_name,
            slug=store.slug,
            city=store.city,
            country=store.country,
            level=company.verification_level,
        )
    return CompanyMini(
        id=company_id, name=company.legal_name, country=company.country, level=company.verification_level
    )


# ------------------------------------------------------------------ offers
def offer_hash(o: Offer) -> str:
    """A fingerprint of exactly the numbers a person saw. Accept must send it back, so "Accept USD 905" cannot accept
    anything else."""
    parts = [
        o.id,
        f"{Decimal(o.price):.2f}",
        o.currency,
        f"{Decimal(o.qty):.3f}",
        o.unit,
        o.incoterm,
        o.port or "",
        o.payment_terms or "",
        "" if o.lead_time_days is None else str(o.lead_time_days),
        o.valid_until.astimezone(UTC).replace(microsecond=0).isoformat(),
        o.status,
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def offer_out(o: Offer, my_company_id: str) -> OfferOut:
    return OfferOut(
        id=o.id,
        thread_id=o.thread_id,
        from_me=o.from_company_id == my_company_id,
        status=o.status,
        price=o.price,
        currency=o.currency,
        qty=o.qty,
        unit=o.unit,
        incoterm=o.incoterm,
        port=o.port,
        payment_terms=o.payment_terms,
        lead_time_days=o.lead_time_days,
        valid_until=o.valid_until,
        note=o.note,
        total=total_of(o.price, o.qty),
        parent_offer_id=o.parent_offer_id,
        created_at=o.created_at,
        offer_hash=offer_hash(o),
    )


def offer_line(o: Offer) -> str:
    return f"{o.currency} {Decimal(o.price):,.2f} / {o.unit}, {Decimal(o.qty):,.3f}".replace(".000", "") + f" {o.unit}"


async def pending_offer(session: AsyncSession, thread_id: str) -> Offer | None:
    return (
        await session.execute(select(Offer).where(Offer.thread_id == thread_id, Offer.status == "pending"))
    ).scalar_one_or_none()


# ------------------------------------------------------------------ messages
async def add_message(
    session: AsyncSession,
    thread: Thread,
    *,
    type: str,
    sender_user_id: str | None = None,
    sender_company_id: str | None = None,
    body: str | None = None,
    client_id: str | None = None,
    offer_id: str | None = None,
    attachment_id: str | None = None,
    sample_id: str | None = None,
    masked: bool = False,
    original_body: str | None = None,
) -> Message:
    """Writes the row, moves the thread forward and announces it, all in the caller's transaction."""
    row = Message(
        thread_id=thread.id,
        type=type,
        sender_user_id=sender_user_id,
        sender_company_id=sender_company_id,
        body=body,
        client_id=client_id,
        offer_id=offer_id,
        attachment_id=attachment_id,
        sample_id=sample_id,
        masked=masked,
        original_body=original_body,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    thread.last_message_id = row.id
    thread.last_message_at = row.created_at
    thread.updated_at = row.created_at
    await session.flush()
    await thread_event(session, thread.id, "message", "message.new", both(thread), {"message_id": row.id})
    return row


async def system_message(session: AsyncSession, thread: Thread, text: str) -> Message:
    return await add_message(session, thread, type="system", body=text)


async def offer_event(session: AsyncSession, thread: Thread, offer: Offer) -> None:
    await thread_event(
        session, thread.id, "offer", "offer.updated", both(thread), {"offer_id": offer.id, "status": offer.status}
    )


async def messages_out(session: AsyncSession, rows: list[Message], my_company_id: str) -> list[MessageOut]:
    """Batch-loads offers, files and samples so a page of 30 messages costs four queries, not ninety."""
    offer_ids = [m.offer_id for m in rows if m.offer_id and not m.hidden_at]
    file_ids = [m.attachment_id for m in rows if m.attachment_id and not m.hidden_at]
    sample_ids = [m.sample_id for m in rows if m.sample_id and not m.hidden_at]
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
    samples = (
        {
            s.id: (s, title)
            for s, title in (
                await session.execute(
                    select(SampleRequest, Product.title)
                    .outerjoin(Product, Product.id == SampleRequest.product_id)
                    .where(SampleRequest.id.in_(sample_ids))
                )
            ).all()
        }
        if sample_ids
        else {}
    )
    out: list[MessageOut] = []
    for m in rows:
        removed = m.hidden_at is not None
        offer = offers.get(m.offer_id) if m.offer_id and not removed else None
        file = files.get(m.attachment_id) if m.attachment_id and not removed else None
        sample = samples.get(m.sample_id) if m.sample_id and not removed else None
        out.append(
            MessageOut(
                id=m.id,
                ref=m.ref,
                type=m.type,
                body=None if removed else m.body,
                masked=m.masked,
                removed=removed,
                from_me=None if m.sender_company_id is None else m.sender_company_id == my_company_id,
                sender_user_id=m.sender_user_id,
                created_at=m.created_at,
                offer=offer_out(offer, my_company_id) if offer else None,
                file=FileOut(id=file.id, name=file.name, mime=file.mime, size_bytes=file.size_bytes) if file else None,
                sample=(
                    SampleBrief(
                        id=sample[0].id,
                        status=sample[0].status,
                        type=sample[0].type,
                        qty=sample[0].qty,
                        unit=sample[0].unit,
                        product_title=sample[1],
                    )
                    if sample
                    else None
                ),
                client_id=m.client_id if m.sender_company_id == my_company_id else None,
            )
        )
    return out


async def other_last_read(session: AsyncSession, thread: Thread, my_company_id: str) -> int:
    value = (
        await session.execute(
            select(func.max(ThreadMember.last_read_message_id)).where(
                ThreadMember.thread_id == thread.id, ThreadMember.company_id == other_of(thread, my_company_id)
            )
        )
    ).scalar_one()
    return int(value or 0)


def deal_out(d: Deal, buyer: CompanyMini, seller: CompanyMini) -> DealOut:
    return DealOut(
        id=d.id,
        thread_id=d.thread_id,
        rfq_id=d.rfq_id,
        product_title=d.product_title,
        qty=d.qty,
        unit=d.unit,
        price=d.price,
        currency=d.currency,
        incoterm=d.incoterm,
        port=d.port,
        payment_terms=d.payment_terms,
        lead_time_days=d.lead_time_days,
        total=d.total,
        agreed_at=d.agreed_at,
        status=d.status,
        buyer=buyer,
        seller=seller,
    )


def now() -> datetime:
    return datetime.now(UTC)

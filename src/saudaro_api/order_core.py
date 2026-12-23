"""Orders in Module 4: creation from a deal, the milestone writes and the order's own state changes (doc 4 and 5)."""

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_upsert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import audit
from saudaro_api import document_core as dc
from saudaro_api import order_base as ob
from saudaro_api import payment_core as pc
from saudaro_api import terms as tm
from saudaro_api.chat_core import system_message
from saudaro_api.deps import Member
from saudaro_api.models import Company, CompanyMember
from saudaro_api.models_chat import Deal, Thread
from saudaro_api.models_m2 import Category, CertificationType, Product, ProductCertification, StoreProfile
from saudaro_api.models_m3 import Rfq
from saudaro_api.models_orders import (
    NumberCounter,
    Order,
    OrderEvent,
    OrderMilestone,
    OrderTask,
    PaymentInstruction,
    PaymentSettings,
    Shipment,
)
from saudaro_api.payment_details import BankDetails, seal, unseal
from saudaro_api.security import FieldCrypto

DEFAULT_LEAD_DAYS = 30
AUTO_COMPLETE_DAYS = 7
CANCEL_REASONS = {
    "seller_cannot_ship": "The seller cannot ship in time",
    "cannot_pay": "We cannot pay",
    "terms_changed": "Terms changed",
    "other": "Other",
}
LOAD_TERMS = {"EXW", "FCA", "FAS", "FOB"}
FOOD_WORDS = re.compile(
    r"food|agri|fruit|vegetable|rice|grain|spice|tea\b|coffee|seafood|meat|dairy|plant|seed|nut|oil|sugar|flour|bean",
    re.I,
)


def _now() -> datetime:
    return datetime.now(UTC)


async def next_number(session: AsyncSession, kind: str, prefix: str) -> str:
    """ORD-2026-0192: the year and a counter that only grows, per year, never reused."""
    year = _now().year
    await session.execute(pg_upsert(NumberCounter).values(kind=kind, year=year, last=0).on_conflict_do_nothing())
    last = (
        await session.execute(
            update(NumberCounter)
            .where(NumberCounter.kind == kind, NumberCounter.year == year)
            .values(last=NumberCounter.last + 1)
            .returning(NumberCounter.last)
        )
    ).scalar_one()
    return f"{prefix}-{year}-{last:04d}"


async def _product_flags(session: AsyncSession, thread: Thread, rfq: Rfq | None) -> dict[str, Any]:
    category_id = rfq.category_id if rfq else None
    product: Product | None = None
    if thread.product_id:
        product = (await session.execute(select(Product).where(Product.id == thread.product_id))).scalar_one_or_none()
        category_id = category_id or (product.category_id if product else None)
    names: list[str] = []
    cursor = category_id
    for _ in range(4):
        if not cursor:
            break
        cat = (await session.execute(select(Category).where(Category.id == cursor))).scalar_one_or_none()
        if cat is None:
            break
        names.append(f"{cat.slug} {cat.name}")
        cursor = cat.parent_id
    halal = False
    if product:
        halal = (
            await session.execute(
                select(func.count())
                .select_from(ProductCertification)
                .join(CertificationType, CertificationType.id == ProductCertification.certification_type_id)
                .where(ProductCertification.product_id == product.id, CertificationType.code == "halal")
            )
        ).scalar_one() > 0
    return {
        "food": bool(FOOD_WORDS.search(" ".join(names))),
        "halal": halal,
        "hs_code": (rfq.hs_code if rfq and rfq.hs_code else None) or (product.hs_code if product else None),
        "load_port": product.loading_port if product else None,
    }


async def _owner_of(session: AsyncSession, company_id: str) -> str | None:
    return (
        await session.execute(
            select(CompanyMember.user_id)
            .where(
                CompanyMember.company_id == company_id, CompanyMember.role == "owner", CompanyMember.status == "active"
            )
            .limit(1)
        )
    ).scalar_one_or_none()


async def create_from_deal(session: AsyncSession, crypto: FieldCrypto, deal_id: str) -> Order | None:
    """One deal makes exactly one order, even when the event repeats. Returns None for a repeat."""
    deal = (
        await session.execute(
            select(Deal).where(Deal.id == deal_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if deal is None:
        return None
    if (await session.execute(select(Order.id).where(Order.deal_id == deal.id))).first() is not None:
        return None
    thread = (await session.execute(select(Thread).where(Thread.id == deal.thread_id))).scalar_one()
    rfq = (
        (await session.execute(select(Rfq).where(Rfq.id == deal.rfq_id))).scalar_one_or_none() if deal.rfq_id else None
    )
    flags = await _product_flags(session, thread, rfq)
    code = tm.resolve(deal.payment_terms)
    terms = tm.TERMS[code]
    now = _now()
    ship_by = (
        now + timedelta(days=deal.lead_time_days) if deal.lead_time_days else now + timedelta(days=DEFAULT_LEAD_DAYS)
    )
    canon = {
        "price": str(deal.price), "qty": str(deal.qty), "unit": deal.unit, "currency": deal.currency,
        "incoterm": deal.incoterm, "port": deal.port, "terms": code, "lead": deal.lead_time_days,
    }  # fmt: skip
    order = Order(
        number=await next_number(session, "order", "ORD"),
        deal_id=deal.id,
        buyer_company_id=deal.buyer_company_id,
        seller_company_id=deal.seller_company_id,
        store_id=deal.seller_company_id,
        rfq_id=deal.rfq_id,
        thread_id=deal.thread_id,
        product_title=deal.product_title or (rfq.product_name if rfq and rfq.product_name else "Goods"),
        quantity=deal.qty,
        unit=deal.unit,
        unit_price=deal.price,
        currency=deal.currency,
        total=deal.total,
        incoterm=deal.incoterm,
        load_port=deal.port if deal.incoterm in LOAD_TERMS else flags["load_port"],
        discharge_port=None if deal.incoterm in LOAD_TERMS else deal.port,
        hs_code=flags["hs_code"],
        payment_terms=code,
        payment_terms_text=deal.payment_terms if code == "OTHER" else None,
        payment_method=terms.method,
        inspection_agreed=any(s[1] == "after_inspection" for s in terms.steps),
        lead_time_days=deal.lead_time_days,
        ship_by=ship_by,
        terms_hash=hashlib.sha256(json.dumps(canon, sort_keys=True).encode()).hexdigest(),
        related_party=await pc.related_party(session, crypto, deal.buyer_company_id, deal.seller_company_id),
    )
    session.add(order)
    await session.flush()
    await session.refresh(order)
    has_gate = any(s[1] in ("on_order", "lc") for s in terms.steps)
    plan = [
        ("confirmed", "done", None, None),
        ("payment_gate", "current" if has_gate else "skipped", None, None),
        ("production", "current", ship_by, 0),
        ("inspection", "pending" if order.inspection_agreed else "skipped", None, None),
        ("shipped", "pending", ship_by, None),
        ("delivered", "pending", None, None),
    ]
    for position, (mcode, status, due, progress) in enumerate(plan, start=1):
        session.add(
            OrderMilestone(
                order_id=order.id, code=mcode, position=position, status=status, due_at=due, progress=progress,
                done_at=now if status in ("done", "skipped") else None,
            )
        )  # fmt: skip
    await session.flush()
    await pc.create_plan(session, order)
    await dc.create_slots(session, order, needs_phyto=flags["food"], halal=flags["halal"])
    await _auto_share_template(session, crypto, order)
    await ob.log(session, order, "order.created", data={"deal_id": deal.id})
    deal.status = "handed_over"
    await ob.tell(session, order, None, "order.created")
    await ob.emit(session, order)
    await audit.write(session, "order.created", company_id=order.seller_company_id,
                      metadata={"order_id": order.id, "deal_id": deal.id, "actor": "system"})  # fmt: skip
    return order


async def _auto_share_template(session: AsyncSession, crypto: FieldCrypto, order: Order) -> None:
    """A seller who saved a bank template shares it with every new order (doc 5.3, `template` mode)."""
    settings = (
        await session.execute(select(PaymentSettings).where(PaymentSettings.company_id == order.seller_company_id))
    ).scalar_one_or_none()
    if settings is None or settings.storage_mode != "template" or settings.details_enc is None:
        return
    owner = await _owner_of(session, order.seller_company_id)
    if owner is None:
        return
    details = BankDetails.model_validate(
        unseal(crypto, settings.details_enc, context=pc.settings_ctx(order.seller_company_id))
    )
    session.add(
        PaymentInstruction(
            order_id=order.id, version=1, details_enc=seal(crypto, details, context=pc.instruction_ctx(order.id)),
            reference=order.number, shared_by=owner,
        )
    )  # fmt: skip
    await session.flush()
    await ob.tell(session, order, ob.BUYER, "payment.details_shared")


async def handle_deal_agreed(session: AsyncSession, crypto: FieldCrypto, payload: dict[str, Any]) -> None:
    await create_from_deal(session, crypto, str(payload["deal_id"]))


# ------------------------------------------------------------------ writes by the seller
def _open(order: Order) -> None:
    if order.status not in ob.OPEN_ORDER:
        raise ob.bad_state()


def _live(order: Order) -> None:
    if order.status in ("completed", "cancelled"):
        raise ob.bad_state()


async def set_production(session: AsyncSession, order: Order, member: Member, progress: int, note: str | None) -> None:
    _open(order)
    ms = await ob.milestone_map(session, order.id)
    prod = ms["production"]
    old = prod.progress or 0
    if progress < old and not note:
        raise ob.field_errors([{"field": "note", "message": "Add a note when production goes down."}])
    prod.progress = progress
    prod.note = note or prod.note
    if progress >= 100:
        prod.status, prod.done_at, prod.done_by = "done", _now(), member.user_id
    else:
        prod.status, prod.done_at, prod.done_by = "current", None, None
    await session.flush()
    await ob.refresh_status(session, order)
    if order.inspection_agreed and progress > 50:
        await ob.open_task(session, order, ob.BUYER, "book_inspection", "task.book_inspection")
    if progress > 80:
        await ob.open_task(session, order, ob.BUYER, "confirm_shipping_instructions", "task.confirm_shipping")
    await ob.log(
        session, order, "order.production", side=ob.SELLER, user_id=member.user_id, data={"progress": progress}
    )
    if progress >= 100 and old < 100:
        await ob.tell(session, order, ob.BUYER, "order.production_done", actor_side=ob.SELLER)
        await pc.evaluate_unlocks(session, order)
    await ob.touch(session, order)
    await ob.emit(session, order)


async def put_shipment(session: AsyncSession, order: Order, member: Member, fields: dict[str, Any]) -> Shipment:
    _live(order)
    row = (
        await session.execute(select(Shipment).where(Shipment.order_id == order.id).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        row = Shipment(order_id=order.id)
        session.add(row)
    for key, value in fields.items():
        setattr(row, key, value)
    row.updated_at = _now()
    await session.flush()
    await ob.log(session, order, "order.shipment", side=ob.SELLER, user_id=member.user_id)
    await ob.touch(session, order)
    await ob.emit(session, order)
    return row


async def set_inspection(
    session: AsyncSession, order: Order, side: str, member: Member, *, inspector: str, on: date, place: str | None,
    result: str | None,
) -> None:  # fmt: skip
    _open(order)
    ms = await ob.milestone_map(session, order.id)
    insp = ms["inspection"]
    if insp.status == "skipped" and not order.inspection_agreed:
        order.inspection_agreed = True
        insp.status = "current"
        slot = await dc.slot_of(session, order.id, "pre_shipment_inspection")
        slot.required = True
    insp.inspector, insp.inspection_date, insp.inspection_place = inspector, on, place
    insp.due_at = datetime(on.year, on.month, on.day, tzinfo=UTC)
    if insp.status == "pending":
        insp.status = "current"
    insp.result = result
    await ob.close_tasks(session, order.id, "book_inspection")
    if result == "passed":
        insp.status, insp.done_at, insp.done_by = "done", _now(), member.user_id
    await session.flush()
    await ob.log(session, order, "order.inspection", side=side, user_id=member.user_id, data={"result": result})
    if result == "passed":
        await ob.tell(session, order, ob.other(side), "order.inspection_done", actor_side=side)
        await pc.evaluate_unlocks(session, order)
    await ob.touch(session, order)
    await ob.emit(session, order)


async def confirm_shipping_instructions(
    session: AsyncSession, order: Order, member: Member, consignee: str, notify_party: str
) -> None:
    from saudaro_api.names import normalise

    _open(order)
    lc = await dc.slot_of(session, order.id, "letter_of_credit")
    lc_file = await dc.current_file(session, lc)
    lc_consignee = (lc_file.parties or {}).get("consignee") if lc_file else None
    if lc_consignee and normalise(lc_consignee) != normalise(consignee):
        raise ob.field_errors([{"field": "consignee", "message": "The consignee must match the letter of credit."}])
    row = (
        await session.execute(select(Shipment).where(Shipment.order_id == order.id).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        row = Shipment(order_id=order.id)
        session.add(row)
    row.consignee_name, row.notify_party_name = consignee, notify_party
    row.shipping_instructions_confirmed_at = _now()
    await session.flush()
    await ob.close_tasks(session, order.id, "confirm_shipping_instructions")
    await ob.log(session, order, "order.shipping_instructions", side=ob.BUYER, user_id=member.user_id)
    await ob.touch(session, order)
    await ob.emit(session, order)


async def ship(session: AsyncSession, order: Order, member: Member, *, ack_unpaid: bool, ack_issues: bool) -> None:
    if order.status != "in_production":
        raise ob.bad_state("Only an order in production can be marked as shipped.")
    ms = await ob.milestone_map(session, order.id)
    if ms["production"].status != "done" or ms["inspection"].status not in ("done", "skipped"):
        raise ob.conflict("MILESTONE_ORDER", "Production and inspection must be done before shipping.")
    bl = await dc.slot_of(session, order.id, "bill_of_lading")
    bl_file = await dc.current_file(session, bl)
    if order.sea_freight and (bl_file is None or bl_file.is_draft):
        raise ob.conflict("MILESTONE_ORDER", "Upload the final bill of lading first.")
    steps = await pc.steps_of(session, order.id)
    unpaid = [
        s
        for s in steps
        if s.trigger in ("on_order", "lc", "after_inspection") and s.status not in ("confirmed", "cancelled")
    ]
    if unpaid and not ack_unpaid:
        raise ob.conflict("UNPAID_STEP", "A payment before shipping is not confirmed yet. Confirm to ship anyway.")
    issues = [i for i in await dc.run_checks(session, order) if i.status == "open"]
    if issues and not ack_issues:
        raise ob.conflict("ISSUES_OPEN", "Some documents have open warnings. Confirm to ship anyway.")
    for i in issues:
        i.status, i.acknowledged_by = "acknowledged", member.user_id
    order.shipped_at = _now()
    await ob.mark_milestone(session, order, "shipped", "done", user_id=member.user_id)
    await dc.wake_arrival_slots(session, order)
    await ob.log(session, order, "order.shipped", side=ob.SELLER, user_id=member.user_id, data={"unpaid": bool(unpaid)})
    await ob.tell(session, order, ob.BUYER, "order.shipped", actor_side=ob.SELLER, extra={"unpaid": bool(unpaid)})
    await pc.evaluate_unlocks(session, order)
    await ob.touch(session, order)
    await ob.emit(session, order)


async def deliver(session: AsyncSession, order: Order, side: str, member: Member) -> None:
    if order.status != "shipped":
        raise ob.bad_state("Only a shipped order can be marked as delivered.")
    order.delivered_at = _now()
    order.auto_complete_at = order.delivered_at + timedelta(days=AUTO_COMPLETE_DAYS)
    await ob.mark_milestone(session, order, "delivered", "done", user_id=member.user_id)
    await ob.log(session, order, "order.delivered", side=side, user_id=member.user_id)
    await ob.tell(session, order, ob.BUYER if side == ob.SELLER else ob.SELLER, "order.delivered", actor_side=side)
    await pc.evaluate_unlocks(session, order)
    await ob.touch(session, order)
    await ob.emit(session, order)


async def complete(session: AsyncSession, order: Order, by: str, user_id: str | None) -> None:
    order.status, order.completed_at, order.completed_by = "completed", _now(), by
    await ob.close_tasks(session, order.id, "upload_document")
    await session.flush()
    await ob.log(session, order, "order.completed", side=ob.BUYER if by == "buyer" else None, user_id=user_id,
                 data={"by": by})  # fmt: skip
    await ob.tell(session, order, None, "order.completed")
    await ob.touch(session, order)
    await ob.emit(session, order)
    from saudaro_api import growth_core

    for company_id in (order.buyer_company_id, order.seller_company_id):
        await growth_core.on_first_deal(session, company_id)
    from saudaro_api import passport_core

    await passport_core.on_order_closed(session, order)
    from saudaro_api import invoice_flow

    await invoice_flow.order_cancelled(session, order.id)


async def goods_received(session: AsyncSession, order: Order, member: Member) -> None:
    if order.dispute_open:
        raise ob.conflict("DISPUTE_OPEN", "This order has an open dispute.")
    if order.status not in ("shipped", "delivered"):
        raise ob.bad_state("Goods can be confirmed once the order is shipped.")
    if order.status == "shipped":
        await deliver(session, order, ob.BUYER, member)
    await complete(session, order, "buyer", member.user_id)


async def auto_complete(session: AsyncSession, order: Order) -> bool:
    """The job: 7 days after delivery with no dispute (or 3 days after a dispute ended)."""
    if order.status != "delivered" or order.dispute_open:
        return False
    if order.auto_complete_at is None or order.auto_complete_at > _now():
        return False
    await complete(session, order, "auto", None)
    return True


async def cancel(session: AsyncSession, order: Order, side: str, member: Member, reason: str, note: str | None) -> None:
    if order.dispute_open:
        raise ob.conflict("DISPUTE_OPEN", "This order has an open dispute.")
    _open(order)
    paid = await pc.cancel_steps(session, order)
    ms = await ob.milestone_map(session, order.id)
    for m in ms.values():
        if m.status in ("pending", "current"):
            m.status = "skipped"
    order.status, order.cancelled_at, order.cancelled_by = "cancelled", _now(), side
    order.cancel_reason, order.cancel_note = reason, note
    await ob.cancel_tasks(session, order.id)
    deal = (await session.execute(select(Deal).where(Deal.id == order.deal_id))).scalar_one_or_none()
    if deal is not None:
        deal.status = "cancelled"
    thread = (await session.execute(select(Thread).where(Thread.id == order.thread_id))).scalar_one_or_none()
    if thread is not None:
        await system_message(session, thread, f"Order {order.number} was cancelled by the {side}.")
    await session.flush()
    if paid > 0:
        await pc.owe_refund(session, order, paid)
    await ob.log(session, order, "order.cancelled", side=side, user_id=member.user_id, data={"reason": reason})
    await ob.tell(session, order, ob.other(side), "order.cancelled", actor_side=side)
    await ob.touch(session, order)
    await ob.emit(session, order)
    from saudaro_api import passport_core

    await passport_core.on_order_closed(session, order)


# ------------------------------------------------------------------ reads
async def counterparty(session: AsyncSession, order: Order, side: str) -> dict[str, Any]:
    other_id = ob.company_of(order, ob.other(side))
    if side == ob.BUYER:
        row = (
            await session.execute(select(StoreProfile).where(StoreProfile.company_id == other_id))
        ).scalar_one_or_none()
        if row is not None:
            return {"store_name": row.display_name, "slug": row.slug, "city": row.city, "country": row.country}
    c = (
        await session.execute(select(Company.legal_name, Company.country, Company.city).where(Company.id == other_id))
    ).one()
    return {"store_name": c.legal_name, "slug": None, "city": c.city, "country": c.country}


def milestone_out(m: OrderMilestone) -> dict[str, Any]:
    out: dict[str, Any] = {
        "code": m.code, "status": m.status, "position": m.position, "due_at": m.due_at, "done_at": m.done_at,
        "progress": m.progress, "note": m.note,
    }  # fmt: skip
    if m.code == "inspection":
        out.update(
            {"inspector": m.inspector, "date": m.inspection_date, "place": m.inspection_place, "result": m.result}
        )
    return out


def task_out(t: OrderTask, now: datetime) -> dict[str, Any]:
    return {
        "id": t.id, "kind": t.kind, "side": t.side, "title_key": t.title_key, "ref_id": t.ref_id, "due_at": t.due_at,
        "overdue": t.due_at is not None and t.due_at < now,
    }  # fmt: skip


def event_out(e: OrderEvent, order: Order) -> dict[str, Any]:
    side = None
    if e.actor_company_id:
        side = ob.side_of(order, e.actor_company_id)
    return {"id": e.id, "kind": e.kind, "actor_side": side, "data": e.data, "at": e.created_at}


def shipment_out(s: Shipment | None) -> dict[str, Any] | None:
    if s is None:
        return None
    return {
        "booking_no": s.booking_no, "carrier": s.carrier, "container_type": s.container_type,
        "container_count": s.container_count, "load_port_code": s.load_port_code,
        "discharge_port_code": s.discharge_port_code, "etd": s.etd, "eta": s.eta, "consignee_name": s.consignee_name,
        "notify_party_name": s.notify_party_name, "shipping_instructions_confirmed_at": s.shipping_instructions_confirmed_at,
        "bl_number": s.bl_number, "tracking_url": s.tracking_url,
    }  # fmt: skip


def order_core_out(order: Order, side: str, cp: dict[str, Any]) -> dict[str, Any]:
    from saudaro_api.money import text

    return {
        "id": order.id, "number": order.number, "status": order.status, "dispute_open": order.dispute_open,
        "payment_on_hold": order.payment_on_hold, "product_title": order.product_title,
        "quantity": format(order.quantity.normalize(), "f"), "unit": order.unit, "unit_price": text(order.unit_price),
        "currency": order.currency, "total": text(order.total), "incoterm": order.incoterm,
        "load_port": order.load_port, "discharge_port": order.discharge_port, "payment_terms": order.payment_terms,
        "payment_terms_text": order.payment_terms_text, "payment_method": order.payment_method,
        "lead_time_days": order.lead_time_days, "ship_by": order.ship_by, "created_at": order.created_at,
        "shipped_at": order.shipped_at, "delivered_at": order.delivered_at, "completed_at": order.completed_at,
        "cancelled_at": order.cancelled_at, "cancelled_by": order.cancelled_by, "cancel_reason": order.cancel_reason,
        "thread_id": order.thread_id, "rfq_id": order.rfq_id, "my_side": side, "counterparty": cp,
    }  # fmt: skip


async def order_detail(session: AsyncSession, order: Order, side: str) -> dict[str, Any]:
    from sqlalchemy import desc

    from saudaro_api.models_orders import OrderDocument, PaymentStep

    now = _now()
    ms = list(
        (
            await session.execute(
                select(OrderMilestone).where(OrderMilestone.order_id == order.id).order_by(OrderMilestone.position)
            )
        ).scalars()
    )
    tasks = list(
        (
            await session.execute(
                select(OrderTask)
                .where(OrderTask.order_id == order.id, OrderTask.status == "open")
                .order_by(OrderTask.due_at.asc().nulls_last(), OrderTask.created_at)
            )
        ).scalars()
    )
    ship = (await session.execute(select(Shipment).where(Shipment.order_id == order.id))).scalar_one_or_none()
    slots = list((await session.execute(select(OrderDocument).where(OrderDocument.order_id == order.id))).scalars())
    steps = list(
        (
            await session.execute(
                select(PaymentStep).where(PaymentStep.order_id == order.id).order_by(PaymentStep.position)
            )
        ).scalars()
    )
    events = list(
        (
            await session.execute(
                select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(desc(OrderEvent.id)).limit(20)
            )
        ).scalars()
    )
    return {
        "order": order_core_out(order, side, await counterparty(session, order, side)),
        "milestones": [milestone_out(m) for m in ms],
        "tasks": [task_out(t, now) for t in tasks if t.side == side],
        "waiting_on_other": sum(1 for t in tasks if t.side != side),
        "shipment": shipment_out(ship),
        "documents": dc.progress(slots),
        "payments": pc.summary(order, steps),
        "activity": [event_out(e, order) for e in events],
        "server_time": now,
    }  # fmt: skip

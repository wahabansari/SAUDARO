"""Orders: list, detail, tasks, production, shipment, inspection, shipping, delivery, completion, cancel (doc 6)."""

from typing import Annotated, Any

from fastapi import APIRouter, File, Header, Query, Request, UploadFile
from sqlalchemy import and_, desc, func, or_, select

from saudaro_api import order_base as ob
from saudaro_api import order_core as oc
from saudaro_api import order_files, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, Svc
from saudaro_api.models import Company
from saudaro_api.models_m2 import StoreProfile
from saudaro_api.models_orders import Order, OrderEvent, OrderTask
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.schemas_orders import (
    CancelIn,
    InspectionIn,
    ProductionIn,
    ShipIn,
    ShipmentIn,
    ShippingInstructionsIn,
)

router = APIRouter(prefix="/v1", tags=["orders"])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]
STATUSES = ("confirmed", "in_production", "shipped", "delivered", "completed", "cancelled")
ACTIVE_STATUSES = ("confirmed", "in_production", "shipped", "delivered")


def _signer(svc: Svc) -> CursorSigner:
    return CursorSigner(svc.settings.field_enc_keys.get_secret_value())


def _mine(company_id: str, role: str | None) -> Any:
    buyer, seller = Order.buyer_company_id == company_id, Order.seller_company_id == company_id
    return buyer if role == "buyer" else seller if role == "seller" else or_(buyer, seller)


@router.get("/orders")
async def list_orders(
    member: AnyMember,
    session: DbSession,
    svc: Svc,
    role: Annotated[str | None, Query(pattern="^(buyer|seller)$")] = None,
    status: Annotated[
        str | None, Query(pattern="^(confirmed|in_production|shipped|delivered|completed|cancelled|active)$")
    ] = None,
    needs_action: bool = False,
    q: Annotated[str | None, Query(max_length=80)] = None,
    cursor: Annotated[str | None, Query(max_length=800)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    me = member.company_id
    where = [_mine(me, role)]
    if status == "active":
        where.append(Order.status.in_(ACTIVE_STATUSES))
    elif status:
        where.append(Order.status == status)
    if q:
        needle = f"%{q.strip().replace('%', '').replace('_', '')}%"
        where.append(or_(Order.number.ilike(needle), Order.product_title.ilike(needle)))
    if needs_action:
        buyer_tasks = select(OrderTask.order_id).where(OrderTask.status == "open", OrderTask.side == ob.BUYER)
        seller_tasks = select(OrderTask.order_id).where(OrderTask.status == "open", OrderTask.side == ob.SELLER)
        where.append(
            or_(
                and_(Order.buyer_company_id == me, Order.id.in_(buyer_tasks)),
                and_(Order.seller_company_id == me, Order.id.in_(seller_tasks)),
            )
        )
    qhash = query_hash({"c": me, "role": role, "status": status, "na": needs_action, "q": q})
    offset = int(_signer(svc).read(cursor, query=qhash)["o"]) if cursor else 0
    rows = (
        (
            await session.execute(
                select(Order)
                .where(*where)
                .order_by(desc(Order.created_at), desc(Order.id))
                .offset(offset)
                .limit(limit + 1)
            )
        )
        .scalars()
        .all()
    )
    page, more = rows[:limit], len(rows) > limit
    buyer_open = set(
        (
            await session.execute(
                select(OrderTask.order_id).where(OrderTask.status == "open", OrderTask.side == ob.BUYER)
            )
        )
        .scalars()
        .all()
    )
    seller_open = set(
        (
            await session.execute(
                select(OrderTask.order_id).where(OrderTask.status == "open", OrderTask.side == ob.SELLER)
            )
        )
        .scalars()
        .all()
    )
    items = []
    for o in page:
        side = ob.side_of(o, me) or ob.BUYER
        other_id = ob.company_of(o, ob.other(side))
        name = (
            await session.execute(select(StoreProfile.display_name).where(StoreProfile.company_id == other_id))
        ).scalar_one_or_none() or (
            await session.execute(select(Company.legal_name).where(Company.id == other_id))
        ).scalar_one()
        items.append(
            {
                "id": o.id, "number": o.number, "status": o.status, "my_side": side, "product_title": o.product_title,
                "quantity": format(o.quantity.normalize(), "f"), "unit": o.unit, "total": f"{o.total:.2f}" if o.currency != "JPY" else f"{o.total:.0f}",
                "currency": o.currency, "counterparty": name, "dispute_open": o.dispute_open,
                "payment_on_hold": o.payment_on_hold, "created_at": o.created_at, "updated_at": o.updated_at,
                "needs_action": o.id in (buyer_open if side == ob.BUYER else seller_open),
            }
        )  # fmt: skip
    counts = dict(
        (await session.execute(select(Order.status, func.count()).where(_mine(me, role)).group_by(Order.status))).all()
    )
    return {
        "items": items,
        "next_cursor": _signer(svc).make({"o": offset + limit}, query=qhash) if more else None,
        "counts": {
            "all": sum(counts.values()),
            "active": sum(counts.get(s, 0) for s in ACTIVE_STATUSES),
            "completed": counts.get("completed", 0),
            "cancelled": counts.get("cancelled", 0),
            **{s: counts.get(s, 0) for s in STATUSES},
        },
    }


@router.get("/orders/{order_id}")
async def get_order(order_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    order, side = await ob.load_order(session, order_id, member.company_id)
    return await oc.order_detail(session, order, side)


@router.get("/orders/{order_id}/activity")
async def activity(
    order_id: str,
    member: AnyMember,
    session: DbSession,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    order, _ = await ob.load_order(session, order_id, member.company_id)
    stmt = select(OrderEvent).where(OrderEvent.order_id == order.id)
    if before:
        stmt = stmt.where(OrderEvent.id < before)
    rows = (await session.execute(stmt.order_by(desc(OrderEvent.id)).limit(limit + 1))).scalars().all()
    page = rows[:limit]
    return {"items": [oc.event_out(e, order) for e in page], "next_before": page[-1].id if len(rows) > limit else None}


@router.get("/me/tasks")
async def my_tasks(member: AnyMember, session: DbSession) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(OrderTask, Order.number, Order.buyer_company_id)
            .join(Order, Order.id == OrderTask.order_id)
            .where(
                OrderTask.status == "open",
                or_(
                    and_(OrderTask.side == ob.BUYER, Order.buyer_company_id == member.company_id),
                    and_(OrderTask.side == ob.SELLER, Order.seller_company_id == member.company_id),
                ),
            )
            .order_by(OrderTask.due_at.asc().nulls_last(), OrderTask.created_at)
            .limit(100)
        )
    ).all()
    stamp = (await session.execute(select(func.now()))).scalar_one()
    return {
        "items": [{**oc.task_out(t, stamp), "order_id": t.order_id, "order_number": number} for t, number, _b in rows],
        "server_time": stamp,
    }


# ------------------------------------------------------------------ uploads (a staged file, used by later calls)
@router.post("/uploads", status_code=201)
async def upload(
    member: AnyMember,
    svc: Svc,
    session: DbSession,
    purpose: Annotated[str, Query(pattern="^(proof|document|evidence|refund|review_photo)$")],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    ob.require_writer(member)
    await throttle_subject(svc, ratelimit.ORDER_UPLOADS, member.user_id)
    token, staged = await order_files.stage(svc, member.user_id, member.company_id, file, purpose)
    _ = session
    return {"file_token": token, "name": staged.name, "size": staged.size, "mime": staged.mime, "sha256": staged.sha256}


# ------------------------------------------------------------------ writes
@router.patch("/orders/{order_id}/production")
async def production(order_id: str, body: ProductionIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    ob.require_side(side, ob.SELLER)
    await oc.set_production(session, order, member, body.progress, body.note)
    return await oc.order_detail(session, order, side)


@router.put("/orders/{order_id}/shipment")
async def shipment(order_id: str, body: ShipmentIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    ob.require_side(side, ob.SELLER)
    fields = body.model_dump(exclude_unset=True)
    url = fields.get("tracking_url")
    if url and not str(url).lower().startswith("https://"):
        raise ob.field_errors([{"field": "tracking_url", "message": "Use an https link."}])
    row = await oc.put_shipment(session, order, member, fields)
    return oc.shipment_out(row) or {}


@router.post("/orders/{order_id}/inspection")
async def inspection(order_id: str, body: InspectionIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    await oc.set_inspection(session, order, side, member, inspector=body.inspector, on=body.date, place=body.place,
                            result=body.result)  # fmt: skip
    return await oc.order_detail(session, order, side)


@router.post("/orders/{order_id}/shipping-instructions")
async def shipping_instructions(
    order_id: str, body: ShippingInstructionsIn, member: AnyMember, session: DbSession
) -> dict[str, Any]:
    ob.require_writer(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    ob.require_side(side, ob.BUYER)
    await oc.confirm_shipping_instructions(session, order, member, body.consignee, body.notify_party)
    return await oc.order_detail(session, order, side)


@router.post("/orders/{order_id}/ship")
async def ship(
    order_id: str, body: ShipIn, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        ob.require_side(side, ob.SELLER)
        await oc.ship(session, order, member, ack_unpaid=body.ack_unpaid, ack_issues=body.ack_issues)
        await ob.audit(session, request, member, "order.status_changed", order_id=order.id, status="shipped")
        return ob.jsonable(await oc.order_detail(session, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"order.ship:{order_id}", run)


@router.post("/orders/{order_id}/delivered")
async def delivered(
    order_id: str, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        await oc.deliver(session, order, side, member)
        await ob.audit(session, request, member, "order.status_changed", order_id=order.id, status="delivered")
        return ob.jsonable(await oc.order_detail(session, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"order.delivered:{order_id}", run)


@router.post("/orders/{order_id}/goods-received")
async def goods_received(
    order_id: str, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        ob.require_side(side, ob.BUYER)
        await oc.goods_received(session, order, member)
        await ob.audit(session, request, member, "order.status_changed", order_id=order.id, status="completed")
        return ob.jsonable(await oc.order_detail(session, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"order.received:{order_id}", run)


@router.post("/orders/{order_id}/cancel")
async def cancel(
    order_id: str, body: CancelIn, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        if order.status in ("shipped", "delivered", "completed"):
            raise ob.bad_state("An order can be cancelled before it ships.")
        await oc.cancel(session, order, side, member, body.reason, body.note)
        await ob.audit(session, request, member, "order.cancelled", order_id=order.id, reason=body.reason)
        return ob.jsonable(await oc.order_detail(session, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"order.cancel:{order_id}", run)

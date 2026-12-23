"""Shared pieces of Module 4: loading an order as one of its two parties, the activity feed, tasks,
notices and live events. Every other order module builds on this one, and this one builds on none of them."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from pydantic import BaseModel
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models_orders import Order, OrderEvent, OrderMilestone, OrderTask
from saudaro_api.notify import notify
from saudaro_api.offer_core import parse_key, remember_answer, stored_answer
from saudaro_api.realtime import notify_event
from saudaro_api.rfq_core import audit_as, field_errors, not_found, uuid_or_404

BUYER = "buyer"
SELLER = "seller"
OPEN_ORDER = ("confirmed", "in_production")
WRITE_ROLES = ("owner", "admin", "sales")
ADMIN_ROLES = ("owner", "admin")
MILESTONE_CODES = ("confirmed", "payment_gate", "production", "inspection", "shipped", "delivered")


def conflict(code: str, message: str, status: int = 409, **extra: Any) -> AppError:
    return AppError(code, message, status, extra=extra or None)


def bad_state(message: str = "This is not allowed in the order's current status.") -> AppError:
    return conflict("ORDER_BAD_STATE", message)


def forbidden(message: str = "Your role does not allow this action.") -> AppError:
    return AppError("FORBIDDEN", message, 403)


def side_of(order: Order, company_id: str) -> str | None:
    if company_id == order.buyer_company_id:
        return BUYER
    if company_id == order.seller_company_id:
        return SELLER
    return None


def other(side: str) -> str:
    return SELLER if side == BUYER else BUYER


def company_of(order: Order, side: str) -> str:
    return order.buyer_company_id if side == BUYER else order.seller_company_id


async def load_order(session: AsyncSession, order_id: str, company_id: str, *, lock: bool = False) -> tuple[Order, str]:
    """The order and my side of it. Anyone who is not a party gets the same NOT_FOUND as for a missing id."""
    oid = uuid_or_404(order_id)
    stmt = select(Order).where(
        Order.id == oid, or_(Order.buyer_company_id == company_id, Order.seller_company_id == company_id)
    )
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    order = (await session.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise not_found()
    side = side_of(order, company_id)
    if side is None:
        raise not_found()
    return order, side


def require_side(side: str, wanted: str) -> None:
    if side != wanted:
        raise forbidden(f"Only the {wanted} can do this.")


def require_role(member: Member, roles: tuple[str, ...]) -> None:
    if member.role not in roles:
        raise forbidden()


def require_writer(member: Member) -> None:
    require_role(member, WRITE_ROLES)


def require_admin(member: Member) -> None:
    require_role(member, ADMIN_ROLES)


# ------------------------------------------------------------------ activity, tasks, live events
async def log(
    session: AsyncSession,
    order: Order,
    kind: str,
    *,
    side: str | None = None,
    user_id: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """One line of the activity feed. Never edited later; `data` holds ids and numbers only."""
    session.add(
        OrderEvent(
            order_id=order.id,
            kind=kind,
            actor_company_id=company_of(order, side) if side else None,
            actor_user_id=user_id,
            text_key=kind,
            data=data or {},
        )
    )
    await session.flush()


async def emit(session: AsyncSession, order: Order, event: str = "order.updated", **ids: Any) -> None:
    await notify_event(
        session,
        event,
        companies=[order.buyer_company_id, order.seller_company_id],
        data={"order_id": order.id, **ids},
    )


async def touch(session: AsyncSession, order: Order) -> None:
    order.updated_at = datetime.now(UTC)
    await session.flush()


async def open_task(
    session: AsyncSession,
    order: Order,
    side: str,
    kind: str,
    title_key: str,
    *,
    ref_id: str | None = None,
    due_at: datetime | None = None,
) -> None:
    """One open task per (order, kind, ref): asking twice changes nothing."""
    stmt = select(OrderTask.id).where(
        OrderTask.order_id == order.id, OrderTask.kind == kind, OrderTask.status == "open", OrderTask.side == side
    )
    stmt = stmt.where(OrderTask.ref_id == ref_id) if ref_id else stmt.where(OrderTask.ref_id.is_(None))
    if (await session.execute(stmt.limit(1))).first() is not None:
        return
    session.add(OrderTask(order_id=order.id, side=side, kind=kind, ref_id=ref_id, title_key=title_key, due_at=due_at))
    await session.flush()


async def close_tasks(session: AsyncSession, order_id: str, kind: str, *, ref_id: str | None = None) -> None:
    stmt = update(OrderTask).where(OrderTask.order_id == order_id, OrderTask.kind == kind, OrderTask.status == "open")
    if ref_id:
        stmt = stmt.where(OrderTask.ref_id == ref_id)
    await session.execute(stmt.values(status="done", updated_at=datetime.now(UTC)))


async def cancel_tasks(session: AsyncSession, order_id: str) -> None:
    await session.execute(
        update(OrderTask)
        .where(OrderTask.order_id == order_id, OrderTask.status == "open")
        .values(status="cancelled", updated_at=datetime.now(UTC))
    )


async def tell(
    session: AsyncSession,
    order: Order,
    to: str | None,
    kind: str,
    *,
    actor_side: str | None = None,
    exclude_user: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """In-app notice (and email when the kind allows it) to one side, or to both when `to` is None."""
    companies = [order.buyer_company_id, order.seller_company_id] if to is None else [company_of(order, to)]
    data = {"order_id": order.id, "number": order.number, **(extra or {})}
    actor = company_of(order, actor_side) if actor_side else None
    await notify(session, companies, kind, data, exclude_user=exclude_user, actor=actor)


# ------------------------------------------------------------------ milestones and status
async def milestone_map(session: AsyncSession, order_id: str) -> dict[str, OrderMilestone]:
    rows = (
        await session.execute(
            select(OrderMilestone)
            .where(OrderMilestone.order_id == order_id)
            .order_by(OrderMilestone.position)
            .execution_options(populate_existing=True)
        )
    ).scalars()
    return {m.code: m for m in rows}


async def mark_milestone(
    session: AsyncSession,
    order: Order,
    code: str,
    status: str,
    *,
    user_id: str | None = None,
    progress: int | None = None,
    note: str | None = None,
) -> OrderMilestone:
    ms = (await milestone_map(session, order.id))[code]
    ms.status = status
    if progress is not None:
        ms.progress = progress
    if note is not None:
        ms.note = note
    if status in ("done", "skipped"):
        ms.done_at = datetime.now(UTC)
        ms.done_by = user_id
    await session.flush()
    await refresh_status(session, order)
    return ms


async def refresh_status(session: AsyncSession, order: Order) -> None:
    """The status follows the milestones (doc section 4); a flag never changes it."""
    if order.status in ("completed", "cancelled"):
        return
    ms = await milestone_map(session, order.id)
    new = "confirmed"
    if (ms["production"].progress or 0) > 0 or ms["production"].status == "done":
        new = "in_production"
    if ms["shipped"].status == "done":
        new = "shipped"
    if ms["delivered"].status == "done":
        new = "delivered"
    if new != order.status:
        order.status = new
        await touch(session, order)


# ------------------------------------------------------------------ idempotent calls
async def idempotent(
    session: AsyncSession,
    member: Member,
    raw_key: str | None,
    route: str,
    produce: Callable[[], Awaitable[BaseModel]],
    model: type[BaseModel],
    *,
    required: bool = True,
) -> BaseModel:
    """Runs `produce` once per Idempotency-Key. A repeat returns the first answer and changes nothing."""
    key = parse_key(raw_key, required=required)
    if key and (hit := await stored_answer(session, member.user_id, key, route)) is not None:
        return model.model_validate(hit)
    out = await produce()
    if key:
        await remember_answer(session, member.user_id, key, route, 200, out.model_dump(mode="json"))
    return out


async def once(
    session: AsyncSession,
    member: Member,
    raw_key: str | None,
    route: str,
    produce: Callable[[], Awaitable[dict[str, Any]]],
    *,
    required: bool = True,
) -> dict[str, Any]:
    """Like `idempotent`, for routes that answer with a plain dict."""
    key = parse_key(raw_key, required=required)
    if key and (hit := await stored_answer(session, member.user_id, key, route)) is not None:
        return dict(hit)
    out = jsonable(await produce())
    if key:
        await remember_answer(session, member.user_id, key, route, 200, out)
    return out  # type: ignore[no-any-return]


def jsonable(value: Any) -> Any:
    """Plain JSON for the stored answer: datetimes become text and nothing else changes."""
    from fastapi.encoders import jsonable_encoder

    return jsonable_encoder(value)


async def audit(session: AsyncSession, request: Request, member: Member, action: str, **meta: Any) -> None:
    await audit_as(session, request, member, action, {k: str(v) for k, v in meta.items() if v is not None})


__all__ = [
    "ADMIN_ROLES", "BUYER", "MILESTONE_CODES", "OPEN_ORDER", "SELLER", "WRITE_ROLES", "audit", "bad_state",
    "cancel_tasks", "close_tasks", "company_of", "conflict", "emit", "field_errors", "forbidden", "idempotent",
    "jsonable", "load_order", "log", "mark_milestone", "milestone_map", "not_found", "once", "open_task", "other", "refresh_status",
    "require_admin", "require_role", "require_side", "require_writer", "side_of", "tell", "touch", "uuid_or_404",
]  # fmt: skip

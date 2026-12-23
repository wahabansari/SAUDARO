"""Reviews and the deal passport (doc 5.10). The public tables stay read-only for the API; these helpers call the
SECURITY DEFINER functions that read the order itself, so a review or a deal record cannot be invented."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import order_base as ob
from saudaro_api.contactguard import guard
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_orders import Order, OrderReview, PaymentStep, ReviewReply

REVIEW_WINDOW_DAYS = 60
EDIT_HOURS = 24
MAX_PHOTOS = 4


def _now() -> datetime:
    return datetime.now(UTC)


async def on_order_closed(session: AsyncSession, order: Order) -> None:
    """Completed or cancelled: write the deal record and refresh the store's numbers (null under 5 deals)."""
    await session.execute(text("SELECT app.record_order_outcome(CAST(:o AS uuid))"), {"o": order.id})


async def eligibility(session: AsyncSession, order: Order, side: str) -> tuple[bool, str | None]:
    if side != ob.BUYER:
        return False, "only_buyer"
    if order.related_party:
        return False, "related_party"
    if order.status != "completed" or order.completed_at is None:
        return False, "not_completed"
    if _now() - order.completed_at > timedelta(days=REVIEW_WINDOW_DAYS):
        return False, "window_closed"
    steps = (await session.execute(select(PaymentStep.status).where(PaymentStep.order_id == order.id))).scalars().all()
    if any(s not in ("confirmed", "cancelled") for s in steps):
        return False, "unpaid"
    return True, None


async def review_of(session: AsyncSession, order_id: str, *, lock: bool = False) -> OrderReview | None:
    stmt = select(OrderReview).where(OrderReview.order_id == order_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one_or_none()


def check_text(body: str | None, title: str | None, buyer_region: str | None) -> None:
    for field, value in (("body", body), ("title", title)):
        if value and guard(value, region=buyer_region, deal_agreed=False).masked:
            raise AppError(
                "REVIEW_CONTACT_INFO",
                "Do not put emails, phone numbers or links in a review.",
                422,
                extra={"field_errors": [{"field": field, "message": "Remove contact details or links."}]},
            )


def view(row: OrderReview | None, order: Order, side: str, ok: bool, reason: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {"eligible": ok, "reason": reason, "review": None, "can_edit": False}
    if row is not None:
        out["review"] = {
            "id": row.id, "status": row.status, "quality": row.quality, "as_described": row.as_described,
            "communication": row.communication, "shipping_time": row.shipping_time,
            "would_order_again": row.would_order_again, "title": row.title, "body": row.body,
            "photos": list(row.photos), "show_name": row.show_name, "published_at": row.published_at,
            "public_id": row.public_review_id,
        }  # fmt: skip
        out["can_edit"] = (
            row.status == "published" and row.published_at is not None
            and _now() - row.published_at <= timedelta(hours=EDIT_HOURS)
        )  # fmt: skip
    return out


async def save_draft(session: AsyncSession, order: Order, member: Member, fields: dict[str, Any]) -> OrderReview:
    row = await review_of(session, order.id, lock=True)
    if row is not None and row.status != "draft":
        raise ob.conflict("REVIEW_EXISTS", "This order already has a review.")
    if len(fields.get("photos") or []) > MAX_PHOTOS:
        raise ob.field_errors([{"field": "photos", "message": "Add up to 4 photos."}])
    if row is None:
        row = OrderReview(order_id=order.id, store_id=order.store_id or order.seller_company_id,
                          buyer_company_id=order.buyer_company_id)  # fmt: skip
        session.add(row)
    for key, value in fields.items():
        setattr(row, key, value)
    row.updated_at = _now()
    await session.flush()
    return row


def complete(row: OrderReview) -> None:
    missing = [
        f for f in ("quality", "as_described", "communication", "shipping_time", "would_order_again", "title", "body")
        if getattr(row, f) in (None, "")
    ]  # fmt: skip
    if missing:
        raise ob.field_errors([{"field": f, "message": "This is required to publish."} for f in missing])
    if not 5 <= len(row.title or "") <= 80:
        raise ob.field_errors([{"field": "title", "message": "Use 5 to 80 characters."}])
    if not 20 <= len(row.body or "") <= 2000:
        raise ob.field_errors([{"field": "body", "message": "Use 20 to 2000 characters."}])


async def publish(session: AsyncSession, order: Order, member: Member) -> OrderReview:
    ok, reason = await eligibility(session, order, ob.BUYER)
    row = await review_of(session, order.id, lock=True)
    if row is not None and row.status != "draft":
        raise ob.conflict("REVIEW_EXISTS", "This order already has a review.")
    if not ok:
        raise ob.conflict(
            "REVIEW_NOT_ELIGIBLE", "You can review a completed, fully paid order within 60 days.", reason=reason
        )
    if row is None:
        raise ob.field_errors([{"field": "review", "message": "Save the review first."}])
    complete(row)
    region = (
        await session.execute(select(Company.country).where(Company.id == order.buyer_company_id))
    ).scalar_one_or_none()
    check_text(row.body, row.title, region)
    row.status, row.published_at, row.updated_at = "published", _now(), _now()
    await session.flush()
    await session.execute(text("SELECT app.publish_order_review(CAST(:o AS uuid))"), {"o": order.id})
    await session.refresh(row)
    await ob.log(session, order, "review.published", side=ob.BUYER, user_id=member.user_id)
    await ob.tell(session, order, ob.SELLER, "review.received", actor_side=ob.BUYER)
    await ob.emit(session, order)
    return row


async def edit(
    session: AsyncSession, order: Order, member: Member, row: OrderReview, fields: dict[str, Any]
) -> OrderReview:
    if row.status != "published":
        raise ob.conflict("REVIEW_LOCKED", "This review cannot be edited.")
    if row.published_at is None or _now() - row.published_at > timedelta(hours=EDIT_HOURS):
        raise ob.conflict("REVIEW_LOCKED", "A review can be edited for 24 hours after publishing.")
    if len(fields.get("photos") or []) > MAX_PHOTOS:
        raise ob.field_errors([{"field": "photos", "message": "Add up to 4 photos."}])
    for key, value in fields.items():
        setattr(row, key, value)
    complete(row)
    region = (
        await session.execute(select(Company.country).where(Company.id == order.buyer_company_id))
    ).scalar_one_or_none()
    check_text(row.body, row.title, region)
    row.updated_at = _now()
    await session.flush()
    await session.execute(text("SELECT app.publish_order_review(CAST(:o AS uuid))"), {"o": order.id})
    return row


async def load_for_buyer(session: AsyncSession, public_review_id: str, company_id: str) -> tuple[OrderReview, Order]:
    row = (
        await session.execute(
            select(OrderReview)
            .where(OrderReview.public_review_id == ob.uuid_or_404(public_review_id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if row is None or row.buyer_company_id != company_id:
        raise ob.not_found()
    order = (await session.execute(select(Order).where(Order.id == row.order_id))).scalar_one()
    return row, order


async def reply(
    session: AsyncSession, public_review_id: str, company_id: str, member: Member, body: str
) -> ReviewReply:
    rid = ob.uuid_or_404(public_review_id)
    review = (
        await session.execute(
            select(OrderReview).where(OrderReview.public_review_id == rid, OrderReview.status == "published")
        )
    ).scalar_one_or_none()
    if review is None or review.store_id != company_id:
        raise ob.not_found()
    exists = (await session.execute(select(ReviewReply.id).where(ReviewReply.review_id == rid))).first()
    if exists is not None:
        raise ob.conflict("REPLY_EXISTS", "This review already has a reply.")
    row = ReviewReply(review_id=rid, store_id=company_id, body=body, created_by=member.user_id)
    session.add(row)
    await session.flush()
    order = (await session.execute(select(Order).where(Order.id == review.order_id))).scalar_one()
    await ob.tell(session, order, ob.BUYER, "review.reply", actor_side=ob.SELLER)
    return row


async def hide_public(session: AsyncSession, public_review_id: str, reason: str) -> None:
    """Hides a public review (also one that came from an order) and refreshes the store's numbers."""
    rid = ob.uuid_or_404(public_review_id)
    row = (
        await session.execute(select(OrderReview).where(OrderReview.public_review_id == rid).with_for_update())
    ).scalar_one_or_none()
    store_id = await session.execute(
        text("SELECT seller_company_id FROM app.reviews WHERE id = CAST(:r AS uuid)"), {"r": rid}
    )
    seller = store_id.scalar_one_or_none()
    if seller is None:
        raise ob.not_found()
    if row is not None:
        row.status, row.hidden_reason, row.updated_at = "hidden_by_staff", reason[:500], _now()
    await session.execute(text("SELECT app.set_review_status(CAST(:r AS uuid), 'hidden')"), {"r": rid})
    await session.execute(text("SELECT app.refresh_store_stats(CAST(:s AS uuid))"), {"s": seller})

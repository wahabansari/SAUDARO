"""Reviews and store replies (doc 6 and 5.10). The public list lives in `stores_public.py`."""

from typing import Annotated, Any

from fastapi import APIRouter, Header, Request

from saudaro_api import order_base as ob
from saudaro_api import order_files
from saudaro_api import passport_core as pc
from saudaro_api.deps import AnyMember, DbSession, Svc
from saudaro_api.models_m2 import Report
from saudaro_api.schemas_orders import ReviewIn, ReviewReplyIn, ReviewReportIn

router = APIRouter(prefix="/v1", tags=["reviews"])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]


def _fields(body: ReviewIn, svc: Svc, member: Any, *, partial: bool) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=partial, exclude={"photo_tokens"})
    if body.photo_tokens:
        data["photos"] = [
            order_files.read_token(svc, t, member.user_id, "review_photo", "photo_tokens").key
            for t in body.photo_tokens
        ]
    elif "photo_tokens" in body.model_fields_set or not partial:
        data["photos"] = []
    return data


@router.get("/orders/{order_id}/review")
async def get_review(order_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    order, side = await ob.load_order(session, order_id, member.company_id)
    ok, reason = await pc.eligibility(session, order, side)
    return pc.view(await pc.review_of(session, order.id), order, side, ok, reason)


@router.put("/orders/{order_id}/review")
async def save_review(order_id: str, body: ReviewIn, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    ob.require_writer(member)
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    ob.require_side(side, ob.BUYER)
    ok, reason = await pc.eligibility(session, order, side)
    if not ok:
        raise ob.conflict(
            "REVIEW_NOT_ELIGIBLE", "You can review a completed, fully paid order within 60 days.", reason=reason
        )
    row = await pc.save_draft(session, order, member, _fields(body, svc, member, partial=False))
    return pc.view(row, order, side, ok, reason)


@router.post("/orders/{order_id}/review/publish")
async def publish_review(
    order_id: str, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        ob.require_side(side, ob.BUYER)
        row = await pc.publish(session, order, member)
        await ob.audit(session, request, member, "review.published", order_id=order.id)
        ok, reason = await pc.eligibility(session, order, side)
        return ob.jsonable({**pc.view(row, order, side, ok, reason), "public_id": row.public_review_id})  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"review.publish:{order_id}", run)


@router.patch("/reviews/{review_id}")
async def edit_review(
    review_id: str, body: ReviewIn, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_writer(member)
    row, order = await pc.load_for_buyer(session, review_id, member.company_id)
    row = await pc.edit(session, order, member, row, _fields(body, svc, member, partial=True))
    ok, reason = await pc.eligibility(session, order, ob.BUYER)
    return pc.view(row, order, ob.BUYER, ok, reason)


@router.post("/reviews/{review_id}/reply", status_code=201)
async def reply(review_id: str, body: ReviewReplyIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_admin(member)
    row = await pc.reply(session, review_id, member.company_id, member, body.body)
    return {"id": row.id, "review_id": row.review_id, "body": row.body, "created_at": row.created_at}


@router.post("/reviews/{review_id}/report", status_code=201)
async def report(review_id: str, body: ReviewReportIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    from sqlalchemy import select

    from saudaro_api.models_m2 import Review

    rid = ob.uuid_or_404(review_id)
    exists = (await session.execute(select(Review.id).where(Review.id == rid, Review.status == "visible"))).first()
    if exists is None:
        raise ob.not_found()
    row = Report(reporter_id=member.user_id, target_type="review", target_id=rid, reason="other", note=body.reason)
    session.add(row)
    await session.flush()
    return {"id": row.id, "status": "open"}

"""Disputes (doc 6 and 5.9). Staff work on them through `/v1/staff/disputes`."""

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request
from sqlalchemy import desc, or_, select

from saudaro_api import dispute_core as dp
from saudaro_api import money, order_files, ratelimit
from saudaro_api import order_base as ob
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models_orders import Dispute, DisputeEvidence, Order
from saudaro_api.schemas_orders import (
    DisputeIn,
    DisputePatch,
    DisputeReplyIn,
    EvidenceIn,
    ProposalDecisionIn,
)
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

router = APIRouter(prefix="/v1", tags=["disputes"])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]
LINK_SECONDS = 60


def _amount(value: str | None, currency: str) -> Any:
    return money.parse_amount(value, currency, "amount_affected") if value else None


@router.post("/orders/{order_id}/disputes", status_code=201)
async def create(
    order_id: str,
    body: DisputeIn,
    request: Request,
    member: AnyMember,
    session: DbSession,
    svc: Svc,
    key: IdemKey = None,
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        row = await dp.create_draft(
            session, order, side, kind=body.kind, description=body.description,
            preferred_outcome=body.preferred_outcome, amount=_amount(body.amount_affected, order.currency),
        )  # fmt: skip
        if body.send:
            await throttle_subject(svc, ratelimit.DISPUTE_SEND, member.company_id)
            await dp.send(session, svc.storage, order, side, member, row)
            await ob.audit(session, request, member, "dispute.opened", order_id=order.id, dispute_id=row.id)
        return ob.jsonable(await dp.detail(session, row, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"dispute.create:{order_id}", run)


@router.patch("/disputes/{dispute_id}")
async def patch(dispute_id: str, body: DisputePatch, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    if d.raised_by_company_id != member.company_id:
        raise ob.forbidden("Only the company that raised the dispute can change it.")
    fields = body.model_dump(exclude_unset=True)
    if "amount_affected" in fields:
        fields["amount_affected"] = _amount(fields["amount_affected"], order.currency)
    await dp.edit_draft(session, order, side, d, fields)
    return await dp.detail(session, d, order, side)


@router.post("/disputes/{dispute_id}/send")
async def send(
    dispute_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        await throttle_subject(svc, ratelimit.DISPUTE_SEND, member.company_id)
        d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
        await dp.send(session, svc.storage, order, side, member, d)
        await ob.audit(session, request, member, "dispute.opened", order_id=order.id, dispute_id=d.id)
        return ob.jsonable(await dp.detail(session, d, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"dispute.send:{dispute_id}", run)


@router.post("/disputes/{dispute_id}/evidence", status_code=201)
async def add_evidence(
    dispute_id: str, body: EvidenceIn, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_writer(member)
    await throttle_subject(svc, ratelimit.ORDER_UPLOADS, member.user_id)
    d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    staged = order_files.read_token(svc, body.file_token, member.user_id, "evidence")
    row = await dp.add_evidence(session, order, side, member, d, staged, kind=body.kind, note=body.note)
    return dp.evidence_out(row)


@router.delete("/disputes/{dispute_id}/evidence/{evidence_id}")
async def delete_evidence(dispute_id: str, evidence_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    d, _order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    await dp.remove_evidence(session, side, member, d, evidence_id)
    return {"deleted": True}


@router.get("/disputes/{dispute_id}/evidence/{evidence_id}/link")
async def evidence_link(
    dispute_id: str, evidence_id: str, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    d, _order, _side = await dp.load(session, dispute_id, member.company_id)
    row = (
        await session.execute(
            select(DisputeEvidence).where(
                DisputeEvidence.id == ob.uuid_or_404(evidence_id), DisputeEvidence.dispute_id == d.id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise ob.not_found()
    try:
        url = await svc.storage.signed_url(DEAL_BUCKET, row.file_key, LINK_SECONDS)
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    return {"url": url, "expires_in": LINK_SECONDS}


@router.post("/disputes/{dispute_id}/reply")
async def reply(
    dispute_id: str, body: DisputeReplyIn, request: Request, member: AnyMember, session: DbSession, key: IdemKey = None
) -> dict[str, Any]:
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
        await dp.reply(session, order, side, member, d, body.text)
        await ob.audit(session, request, member, "dispute.replied", order_id=order.id, dispute_id=d.id)
        return ob.jsonable(await dp.detail(session, d, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"dispute.reply:{dispute_id}", run)


@router.post("/disputes/{dispute_id}/request-review")
async def request_review(dispute_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    await dp.request_review(session, order, side, member, d)
    return await dp.detail(session, d, order, side)


@router.post("/disputes/{dispute_id}/proposal/decision")
async def proposal_decision(
    dispute_id: str,
    body: ProposalDecisionIn,
    request: Request,
    member: AnyMember,
    session: DbSession,
    key: IdemKey = None,
) -> dict[str, Any]:
    ob.require_admin(member)

    async def run() -> dict[str, Any]:
        d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
        await dp.decide(session, order, side, member, d, body.decision)
        await ob.audit(session, request, member, "dispute.proposal_decided", order_id=order.id, dispute_id=d.id,
                       decision=body.decision)  # fmt: skip
        return ob.jsonable(await dp.detail(session, d, order, side))  # type: ignore[no-any-return]

    return await ob.once(session, member, key, f"dispute.decision:{dispute_id}", run)


@router.post("/disputes/{dispute_id}/agree")
async def agree(dispute_id: str, request: Request, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_admin(member)
    d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    await dp.agree(session, order, side, d)
    await ob.audit(session, request, member, "dispute.resolved", order_id=order.id, dispute_id=d.id, how="agreed")
    return await dp.detail(session, d, order, side)


@router.post("/disputes/{dispute_id}/withdraw")
async def withdraw(dispute_id: str, request: Request, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    d, order, side = await dp.load(session, dispute_id, member.company_id, lock=True)
    await dp.withdraw(session, order, side, d)
    await ob.audit(session, request, member, "dispute.resolved", order_id=order.id, dispute_id=d.id, how="withdrawn")
    return await dp.detail(session, d, order, side)


@router.get("/disputes")
async def list_disputes(
    member: AnyMember,
    session: DbSession,
    status: Annotated[
        str | None, Query(pattern="^(draft|open|responded|under_review|proposed|resolved|withdrawn|active)$")
    ] = None,
    order_id: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    me = member.company_id
    stmt = (
        select(Dispute, Order)
        .join(Order, Order.id == Dispute.order_id)
        .where(
            or_(
                Dispute.raised_by_company_id == me,
                (Dispute.against_company_id == me) & (Dispute.status != "draft"),
            )
        )
    )
    if status == "active":
        stmt = stmt.where(Dispute.status.in_(dp.ACTIVE))
    elif status:
        stmt = stmt.where(Dispute.status == status)
    if order_id:
        stmt = stmt.where(Dispute.order_id == ob.uuid_or_404(order_id))
    rows = (await session.execute(stmt.order_by(desc(Dispute.created_at)).limit(limit))).all()
    return {"items": [dp.dispute_row(d, o, ob.side_of(o, me) or ob.BUYER) for d, o in rows]}


@router.get("/disputes/{dispute_id}")
async def get_dispute(dispute_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    d, order, side = await dp.load(session, dispute_id, member.company_id)
    return await dp.detail(session, d, order, side)

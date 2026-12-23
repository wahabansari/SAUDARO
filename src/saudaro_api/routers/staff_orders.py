"""Staff tools for disputes, reviews and failed order events (doc 6, staff API). Every read of money or evidence
is written to the audit log, and a staff member never moves or holds money: the proposal is a text and a number."""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import desc, select

from saudaro_api import dispute_core as dp
from saudaro_api import money
from saudaro_api import order_base as ob
from saudaro_api import payment_core as pc
from saudaro_api.access import StaffOnly
from saudaro_api.accounts import write_audit
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_chat import Outbox
from saudaro_api.models_orders import Dispute, DisputeEvidence, Order, OrderDocument, OrderDocumentFile
from saudaro_api.schemas_orders import StaffCloseIn, StaffEvidenceRequestIn, StaffProposalIn
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

router = APIRouter(prefix="/v1/staff", tags=["staff"])
LINK_SECONDS = 60
OPEN_STATES = ("open", "responded", "under_review", "proposed")


async def _read_log(session: DbSession, request: Request, staff: Any, order: Order, what: str) -> None:
    await write_audit(
        session, request, "staff.read_record", actor=staff.user_id, metadata={"order_id": order.id, "what": what}
    )


@router.get("/disputes")
async def queue(
    staff: StaffOnly,
    session: DbSession,
    status: Annotated[
        str, Query(pattern="^(open|responded|under_review|proposed|active|resolved|withdrawn)$")
    ] = "active",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    stmt = select(Dispute, Order).join(Order, Order.id == Dispute.order_id)
    stmt = stmt.where(Dispute.status.in_(OPEN_STATES) if status == "active" else Dispute.status == status)
    rows = (
        await session.execute(
            stmt.order_by(Dispute.response_due_at.asc().nulls_last(), Dispute.created_at).limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                **dp.dispute_row(d, o, ob.BUYER),
                "buyer_company": o.buyer_company_id,
                "seller_company": o.seller_company_id,
                "proposal_due_at": d.proposal_due_at,
                "review_due_at": d.review_due_at,
            }
            for d, o in rows
        ]
    }


@router.get("/disputes/{dispute_id}")
async def record(dispute_id: str, request: Request, staff: StaffOnly, session: DbSession, svc: Svc) -> dict[str, Any]:
    d, order = await dp.load_staff(session, dispute_id)
    await _read_log(session, request, staff, order, "dispute_record")
    steps = await pc.steps_of(session, order.id)
    docs = (
        await session.execute(
            select(OrderDocument, OrderDocumentFile)
            .outerjoin(OrderDocumentFile, OrderDocument.current_file_id == OrderDocumentFile.id)
            .where(OrderDocument.order_id == order.id)
        )
    ).all()
    evidence = (
        (
            await session.execute(
                select(DisputeEvidence).where(DisputeEvidence.dispute_id == d.id).order_by(DisputeEvidence.created_at)
            )
        )
        .scalars()
        .all()
    )
    links: list[dict[str, Any]] = []
    for e in evidence:
        try:
            url = await svc.storage.signed_url(DEAL_BUCKET, e.file_key, LINK_SECONDS)
        except StorageUnavailable:
            url = None
        links.append({**dp.evidence_out(e), "url": url, "sha256": e.file_sha256})
    names = {
        c.id: c.legal_name
        for c in (
            await session.execute(
                select(Company).where(Company.id.in_([order.buyer_company_id, order.seller_company_id]))
            )
        ).scalars()
    }
    detail = await dp.detail(session, d, order, ob.BUYER)
    detail["evidence"] = links
    return {
        "dispute": detail,
        "order": {
            "id": order.id,
            "number": order.number,
            "status": order.status,
            "product_title": order.product_title,
            "total": money.text(order.total),
            "currency": order.currency,
            "payment_terms": order.payment_terms,
            "buyer": names.get(order.buyer_company_id),
            "seller": names.get(order.seller_company_id),
        },
        "payments": [pc.step_out(s, []) for s in steps],  # amounts and states only; bank details stay masked
        "documents": [{"code": doc.code, "status": doc.status, "version": f.version if f else None} for doc, f in docs],
    }


@router.post("/disputes/{dispute_id}/start-review")
async def start_review(dispute_id: str, request: Request, staff: StaffOnly, session: DbSession) -> dict[str, Any]:
    d, order = await dp.load_staff(session, dispute_id)
    await dp.start_review(session, order, d)
    await write_audit(session, request, "dispute.review_started", actor=staff.user_id, metadata={"dispute_id": d.id})
    return {"id": d.id, "status": d.status}


@router.post("/disputes/{dispute_id}/request-evidence")
async def request_evidence(
    dispute_id: str, body: StaffEvidenceRequestIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, Any]:
    d, order = await dp.load_staff(session, dispute_id)
    await dp.request_evidence(session, order, d, body.side, body.note)
    await write_audit(session, request, "dispute.evidence_requested", actor=staff.user_id,
                      metadata={"dispute_id": d.id, "side": body.side})  # fmt: skip
    return {"id": d.id, "status": d.status}


@router.post("/disputes/{dispute_id}/proposal", status_code=201)
async def proposal(
    dispute_id: str, body: StaffProposalIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, Any]:
    d, order = await dp.load_staff(session, dispute_id)
    amount: Decimal | None = money.parse_amount(body.amount, order.currency) if body.amount else None
    row = await dp.propose(session, order, d, staff.user_id, outcome=body.outcome, amount=amount, reason=body.reason,
                           decide_by=body.decide_by)  # fmt: skip
    await write_audit(session, request, "dispute.proposal_made", actor=staff.user_id,
                      metadata={"dispute_id": d.id, "outcome": body.outcome})  # fmt: skip
    return dp.proposal_out(row)


@router.post("/disputes/{dispute_id}/close")
async def close(
    dispute_id: str, body: StaffCloseIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, Any]:
    d, order = await dp.load_staff(session, dispute_id)
    await dp.close_no_action(session, order, d, body.reason)
    await write_audit(session, request, "dispute.resolved", actor=staff.user_id,
                      metadata={"dispute_id": d.id, "resolution": "no_action"})  # fmt: skip
    return {"id": d.id, "status": d.status}


@router.get("/outbox/dead")
async def dead_letters(
    staff: StaffOnly, session: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> dict[str, Any]:
    rows = (
        await session.execute(select(Outbox).where(Outbox.dead_at.is_not(None)).order_by(desc(Outbox.id)).limit(limit))
    ).scalars()
    return {
        "items": [
            {"id": r.id, "kind": r.kind, "attempts": r.attempts, "last_error": r.last_error, "dead_at": r.dead_at,
             "created_at": r.created_at}
            for r in rows
        ]
    }  # fmt: skip


@router.post("/outbox/{outbox_id}/retry")
async def retry_dead(outbox_id: int, request: Request, staff: StaffOnly, session: DbSession) -> dict[str, Any]:
    row = (await session.execute(select(Outbox).where(Outbox.id == outbox_id).with_for_update())).scalar_one_or_none()
    if row is None or row.dead_at is None:
        raise AppError("NOT_FOUND", "Not found.", 404)
    row.dead_at, row.attempts, row.next_attempt_at, row.last_error = None, 0, None, None
    await write_audit(session, request, "outbox.retried", actor=staff.user_id, metadata={"outbox_id": str(outbox_id)})
    return {"id": row.id, "status": "queued"}

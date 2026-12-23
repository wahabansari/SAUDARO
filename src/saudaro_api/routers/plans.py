"""Plans and limits (docs/backend-module5.md sections 4, 5.6 and 6.2). Billing is manual: a plan request is a
conversation with staff, and a staff member records the grant after they have seen the money outside the platform."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select

from saudaro_api import entitlements as ent
from saudaro_api import order_base as ob
from saudaro_api.access import StaffOnly
from saudaro_api.accounts import write_audit
from saudaro_api.deps import AnyMember, DbSession
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m5 import Plan, PlanEvent, PlanGrant, PlanRequest
from saudaro_api.notify import notify
from saudaro_api.rfq_core import not_found, uuid_or_404
from saudaro_api.schemas_m5 import PlanGrantIn, PlanRequestIn, PlanRequestStaffIn

router = APIRouter(prefix="/v1", tags=["plans"])
staff = APIRouter(prefix="/v1/staff", tags=["staff"])
OPEN = ("requested", "awaiting_payment")
DAYS_PER_MONTH = 30


def plan_out(p: Plan) -> dict[str, Any]:
    return {
        "code": p.code, "name": p.name, "price_usd_month": str(p.price_usd_month), "limits": p.limits,
        "features": p.features, "search_boost": p.search_boost,
    }  # fmt: skip


async def event(session: DbSession, company_id: str, kind: str, **meta: Any) -> None:
    session.add(PlanEvent(company_id=company_id, kind=kind, meta={k: str(v) for k, v in meta.items()}))
    await session.flush()


def request_out(r: PlanRequest, company: str | None = None) -> dict[str, Any]:
    return {
        "id": r.id, "plan_code": r.plan_code, "status": r.status, "contact_note": r.contact_note,
        "staff_note": r.staff_note, "created_at": r.created_at, "decided_at": r.decided_at,
        **({"company_id": r.company_id, "company": company} if company is not None else {}),
    }  # fmt: skip


@router.get("/public/plans")
async def public_plans(session: DbSession, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    rows = (await session.execute(select(Plan).where(Plan.active).order_by(Plan.sort_order))).scalars()
    return {"items": [plan_out(p) for p in rows]}


@router.get("/me/plan")
async def my_plan(member: AnyMember, session: DbSession) -> dict[str, Any]:
    info = await ent.plan_of(session, member.company_id)
    open_request = (
        await session.execute(
            select(PlanRequest).where(PlanRequest.company_id == member.company_id, PlanRequest.status.in_(OPEN))
        )
    ).scalar_one_or_none()
    return {
        "plan": {"code": info.code, "name": info.name, "limits": info.limits, "features": info.features,
                 "source": info.source, "ends_at": info.ends_at, "grace_until": info.grace_until},
        "usage": await ent.usage_summary(session, member.company_id),
        "grants": info.grants,
        "request": request_out(open_request) if open_request else None,
    }  # fmt: skip


@router.post("/plan-requests", status_code=201)
async def create_request(body: PlanRequestIn, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_admin(member)
    taken = (
        await session.execute(
            select(PlanRequest.id).where(PlanRequest.company_id == member.company_id, PlanRequest.status.in_(OPEN))
        )
    ).first()
    if taken:
        raise AppError("PLAN_REQUEST_EXISTS", "You already have an open plan request.", 409)
    row = PlanRequest(
        company_id=member.company_id,
        plan_code=body.plan_code,
        requested_by=member.user_id,
        contact_note=body.contact_note,
    )
    session.add(row)
    await session.flush()
    await event(session, member.company_id, "request_created", plan=body.plan_code)
    return request_out(row)


@router.delete("/plan-requests/{request_id}", status_code=204)
async def cancel_request(request_id: str, member: AnyMember, session: DbSession) -> Response:
    ob.require_admin(member)
    row = (
        await session.execute(
            select(PlanRequest)
            .where(PlanRequest.id == uuid_or_404(request_id), PlanRequest.company_id == member.company_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    if row.status not in OPEN:
        raise AppError("CONFLICT", "This request is already closed.", 409)
    row.status, row.updated_at = "cancelled", datetime.now(UTC)
    await session.flush()
    return Response(status_code=204)


# ------------------------------------------------------------------ staff
@staff.get("/plan-requests")
async def staff_requests(
    who: StaffOnly, session: DbSession, status: Annotated[str | None, Query(max_length=20)] = None
) -> dict[str, Any]:
    stmt = select(PlanRequest, Company.legal_name).join(Company, Company.id == PlanRequest.company_id)
    stmt = stmt.where(PlanRequest.status == status) if status else stmt.where(PlanRequest.status.in_(OPEN))
    rows = (await session.execute(stmt.order_by(PlanRequest.created_at).limit(100))).all()
    return {"items": [request_out(r, name) for r, name in rows]}


@staff.patch("/plan-requests/{request_id}")
async def staff_decide(
    request_id: str, body: PlanRequestStaffIn, request: Request, who: StaffOnly, session: DbSession
) -> dict[str, Any]:
    row = (
        await session.execute(select(PlanRequest).where(PlanRequest.id == uuid_or_404(request_id)).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    if row.status not in OPEN:
        raise AppError("CONFLICT", "This request is already closed.", 409)
    row.status, row.staff_note = body.status, body.staff_note
    row.decided_by, row.decided_at, row.updated_at = who.user_id, datetime.now(UTC), datetime.now(UTC)
    await session.flush()
    await event(session, row.company_id, "request_decided", status=body.status)
    await notify(session, [row.company_id], "plan.request_update", {})
    await write_audit(session, request, "staff.plan_request", actor=who.user_id, company_id=row.company_id,
                      metadata={"request_id": row.id, "status": body.status})  # fmt: skip
    return request_out(row)


@staff.post("/plan-grants", status_code=201)
async def staff_grant(body: PlanGrantIn, request: Request, who: StaffOnly, session: DbSession) -> dict[str, Any]:
    company_id = uuid_or_404(body.company_id)
    if (await session.execute(select(Company.id).where(Company.id == company_id))).first() is None:
        raise not_found()
    now = datetime.now(UTC)
    grant = PlanGrant(
        company_id=company_id, plan_code=body.plan_code, source="purchase" if body.request_id else "staff",
        starts_at=now, ends_at=now + timedelta(days=DAYS_PER_MONTH * body.months), reference=body.reference,
        note=body.note, created_by=who.user_id,
    )  # fmt: skip
    session.add(grant)
    await session.flush()
    if body.request_id:
        pending = (
            await session.execute(
                select(PlanRequest).where(PlanRequest.id == uuid_or_404(body.request_id)).with_for_update()
            )
        ).scalar_one_or_none()
        if pending is not None and pending.company_id == company_id and pending.status in OPEN:
            pending.status, pending.decided_by, pending.decided_at = "activated", who.user_id, now
    await event(session, company_id, "grant_added", plan=body.plan_code, months=body.months)
    await notify(session, [company_id], "plan.activated", {})
    await write_audit(session, request, "staff.plan_grant", actor=who.user_id, company_id=company_id,
                      metadata={"grant_id": grant.id, "plan": body.plan_code})  # fmt: skip
    return {"id": grant.id, "plan_code": grant.plan_code, "starts_at": grant.starts_at, "ends_at": grant.ends_at}


@staff.delete("/plan-grants/{grant_id}", status_code=204)
async def staff_end_grant(grant_id: str, request: Request, who: StaffOnly, session: DbSession) -> Response:
    grant = (
        await session.execute(select(PlanGrant).where(PlanGrant.id == uuid_or_404(grant_id)).with_for_update())
    ).scalar_one_or_none()
    if grant is None:
        raise not_found()
    grant.ends_at = datetime.now(UTC)
    await session.flush()
    await event(session, grant.company_id, "grant_ended", grant_id=grant.id)
    await write_audit(session, request, "staff.plan_grant_ended", actor=who.user_id, company_id=grant.company_id,
                      metadata={"grant_id": grant.id})  # fmt: skip
    return Response(status_code=204)

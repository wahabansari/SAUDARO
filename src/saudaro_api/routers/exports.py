"""CSV exports for the Business plan (docs/backend-module5.md section 6.6). Cells that a spreadsheet would run
as formulas are quoted, and at most a year can be asked for at once."""

import csv
import io
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import or_, select

from saudaro_api import entitlements as ent
from saudaro_api import order_base as ob
from saudaro_api import ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.import_core import safe_cell
from saudaro_api.models import Company
from saudaro_api.models_m5 import Invoice
from saudaro_api.models_orders import Order

router = APIRouter(prefix="/v1/exports", tags=["exports"])
MAX_DAYS = 366
MAX_ROWS = 20_000


def _range(start: date | None, end: date | None) -> tuple[datetime, datetime]:
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=89)
    if start > end or (end - start).days > MAX_DAYS:
        raise AppError("EXPORT_RANGE", "Choose a period of up to one year.", 422)
    return datetime.combine(start, time.min, tzinfo=UTC), datetime.combine(end, time.max, tzinfo=UTC)


def _csv(header: list[str], rows: list[list[object]], name: str) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(c) for c in row])
    return Response(out.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}", "Cache-Control": "no-store"})  # fmt: skip


@router.get("/invoices.csv")
async def invoices_csv(
    member: AnyMember, session: DbSession, svc: Svc, start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> Response:  # fmt: skip
    ob.require_admin(member)
    await ent.require_feature(session, member.company_id, "exports")
    await throttle_subject(svc, ratelimit.EXPORTS, member.company_id)
    low, high = _range(start, end)
    rows = (
        await session.execute(
            select(Invoice).where(Invoice.company_id == member.company_id, Invoice.status != "draft", Invoice.sent_at.between(low, high))
            .order_by(Invoice.sent_at).limit(MAX_ROWS)
        )
    ).scalars().all()  # fmt: skip
    return _csv(
        ["number", "type", "status", "issue_date", "due_or_valid_until", "client", "currency", "subtotal", "freight",
         "insurance", "discount", "total", "paid_at"],
        [[i.number, i.doc_type, i.status, i.issue_date, i.due_date or i.valid_until, i.bill_to_name, i.currency,
          i.subtotal, i.freight, i.insurance, i.discount, i.total, i.paid_at] for i in rows],
        "saudaro-invoices.csv",
    )  # fmt: skip


@router.get("/orders.csv")
async def orders_csv(
    member: AnyMember, session: DbSession, svc: Svc, start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> Response:  # fmt: skip
    ob.require_admin(member)
    await ent.require_feature(session, member.company_id, "exports")
    await throttle_subject(svc, ratelimit.EXPORTS, member.company_id)
    low, high = _range(start, end)
    rows = (
        await session.execute(
            select(Order).where(
                or_(Order.buyer_company_id == member.company_id, Order.seller_company_id == member.company_id),
                Order.created_at.between(low, high),
            ).order_by(Order.created_at).limit(MAX_ROWS)
        )
    ).scalars().all()  # fmt: skip
    names = {
        str(c.id): c.legal_name
        for c in (await session.execute(select(Company).where(Company.id.in_({o.buyer_company_id for o in rows} | {o.seller_company_id for o in rows})))).scalars()
    } if rows else {}  # fmt: skip
    return _csv(
        ["number", "my_side", "status", "counterparty", "product", "quantity", "unit", "currency", "total", "incoterm",
         "payment_terms", "created_at"],
        [[o.number, "seller" if o.seller_company_id == member.company_id else "buyer", o.status,
          names.get(o.buyer_company_id if o.seller_company_id == member.company_id else o.seller_company_id, ""),
          o.product_title, o.quantity, o.unit, o.currency, o.total, o.incoterm, o.payment_terms, o.created_at] for o in rows],
        "saudaro-orders.csv",
    )  # fmt: skip

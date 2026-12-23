"""Invoices (docs/backend-module5.md section 6.1). Seller documents only: Saudaro never takes or sends money."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response, UploadFile
from sqlalchemy import and_, case, func, or_, select

from saudaro_api import brand_core, media, ratelimit
from saudaro_api import entitlements as ent
from saudaro_api import invoice_core as ic
from saudaro_api import invoice_flow as flow
from saudaro_api import order_base as ob
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m5 import Invoice, InvoiceEvent, InvoiceSettings
from saudaro_api.models_orders import Order
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.rfq_core import not_found
from saudaro_api.schemas_m5 import (
    CalculateIn,
    CreditNoteIn,
    InvoiceCreateIn,
    InvoicePatchIn,
    InvoiceSettingsIn,
    MarkPaidIn,
    SendIn,
    VoidIn,
)
from saudaro_api.security import sha256_hex
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]
MAX_PAGE = 50


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/v1", tags=["invoices"], dependencies=[Depends(no_store)])
public = APIRouter(prefix="/v1/public", tags=["invoices"], dependencies=[Depends(no_store)])


# ------------------------------------------------------------------ lists
async def _page(
    session: DbSession, svc: Svc, member: AnyMember, *, mine: bool, status: str | None, doc_type: str | None,
    order_id: str | None, q: str | None, limit: int, cursor: str | None,
) -> dict[str, Any]:  # fmt: skip
    company_col = Invoice.company_id if mine else Invoice.client_company_id
    stmt = select(Invoice).where(company_col == member.company_id)
    if not mine:
        stmt = stmt.where(Invoice.status != "draft")
    if status:
        stmt = stmt.where(Invoice.status == status)
    if doc_type:
        stmt = stmt.where(Invoice.doc_type == doc_type)
    if order_id:
        stmt = stmt.where(Invoice.order_id == order_id)
    if q:
        like = f"%{q.strip()[:60]}%"
        stmt = stmt.where(or_(Invoice.number.ilike(like), Invoice.bill_to_name.ilike(like)))
    signer = CursorSigner(svc.settings.field_enc_keys.get_secret_value())
    qh = query_hash({"m": mine, "s": status, "d": doc_type, "o": order_id, "q": q})
    if cursor:
        c = signer.read(cursor, query=qh)
        at = datetime.fromisoformat(c["t"])
        stmt = stmt.where(or_(Invoice.created_at < at, and_(Invoice.created_at == at, Invoice.id < c["i"])))
    rows = list(
        (await session.execute(stmt.order_by(Invoice.created_at.desc(), Invoice.id.desc()).limit(limit + 1))).scalars()
    )
    more = len(rows) > limit
    rows = rows[:limit]
    side = ic.ISSUER if mine else ic.CLIENT
    out = [await ic.view(session, svc.crypto, r, side, member.role, detail=False) for r in rows]
    nxt = signer.make({"t": rows[-1].created_at.isoformat(), "i": rows[-1].id}, query=qh) if more and rows else None
    return {"items": out, "next_cursor": nxt}


Status = Literal["draft", "sent", "viewed", "accepted", "expired", "overdue", "paid", "void"]
DocT = Literal["proforma", "commercial", "credit_note"]


@router.get("/invoices")
async def list_invoices(
    member: AnyMember, session: DbSession, svc: Svc, status: Status | None = None, doc_type: DocT | None = None,
    order_id: str | None = None, q: Annotated[str | None, Query(max_length=60)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 20, cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> dict[str, Any]:  # fmt: skip
    return await _page(session, svc, member, mine=True, status=status, doc_type=doc_type, order_id=order_id, q=q,
                       limit=limit, cursor=cursor)  # fmt: skip


@router.get("/invoices/received")
async def received(
    member: AnyMember, session: DbSession, svc: Svc, status: Status | None = None, doc_type: DocT | None = None,
    q: Annotated[str | None, Query(max_length=60)] = None, limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 20,
    cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> dict[str, Any]:  # fmt: skip
    return await _page(session, svc, member, mine=False, status=status, doc_type=doc_type, order_id=None, q=q,
                       limit=limit, cursor=cursor)  # fmt: skip


@router.get("/invoices/summary")
async def summary(member: AnyMember, session: DbSession) -> dict[str, Any]:
    """Money is never added across currencies: one row per currency (conflict 4)."""
    month = ent.month_start()
    open_states = ("sent", "viewed", "accepted", "overdue")
    rows = (
        await session.execute(
            select(
                Invoice.currency,
                func.coalesce(func.sum(case((and_(Invoice.doc_type == "commercial", Invoice.status.in_(open_states)), Invoice.total), else_=0)), 0),
                func.coalesce(func.sum(case((and_(Invoice.doc_type == "commercial", Invoice.status == "overdue"), Invoice.total), else_=0)), 0),
                func.coalesce(func.sum(case((and_(Invoice.doc_type == "commercial", Invoice.status == "paid", Invoice.paid_at >= month), Invoice.total), else_=0)), 0),
            )
            .where(Invoice.company_id == member.company_id, Invoice.status != "draft")
            .group_by(Invoice.currency)
            .order_by(Invoice.currency)
        )
    ).all()  # fmt: skip
    counts = dict(
        (
            await session.execute(
                select(Invoice.status, func.count())
                .where(Invoice.company_id == member.company_id)
                .group_by(Invoice.status)
            )
        ).all()
    )
    return {
        "currencies": [
            {"currency": r[0], "outstanding": str(r[1]), "overdue": str(r[2]), "paid_this_month": str(r[3])}
            for r in rows
        ],
        "counts": {k: int(v) for k, v in counts.items()},
    }


@router.get("/invoices/eligible-orders")
async def eligible_orders(member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_role(member, ic.WRITE_ROLES)
    rows = (
        await session.execute(
            select(Order, Company.legal_name)
            .join(Company, Company.id == Order.buyer_company_id)
            .where(Order.seller_company_id == member.company_id, Order.status != "cancelled")
            .order_by(Order.created_at.desc())
            .limit(100)
        )
    ).all()
    have = {
        (r[0], r[1])
        for r in (
            await session.execute(
                select(Invoice.order_id, Invoice.doc_type).where(
                    Invoice.company_id == member.company_id, Invoice.status != "void", Invoice.order_id.is_not(None)
                )
            )
        ).all()
    }
    return {
        "items": [
            {"id": o.id, "number": o.number, "product_title": o.product_title, "currency": o.currency,
             "total": str(o.total), "buyer": name, "has_proforma": (o.id, "proforma") in have,
             "has_commercial": (o.id, "commercial") in have}
            for o, name in rows
        ]
    }  # fmt: skip


@router.post("/invoices/calculate")
async def calculate(body: CalculateIn, member: AnyMember, svc: Svc) -> dict[str, Any]:
    await throttle_subject(svc, ratelimit.INVOICE_CALCULATE, member.user_id)
    totals = ic.totals_for(
        ic.lines_of(body.items), body.currency, body.incoterm, body.freight, body.insurance, body.discount
    )
    return {
        "amounts": [str(a) for a in totals.amounts], "subtotal": str(totals.subtotal), "freight": str(totals.freight),
        "insurance": str(totals.insurance), "discount": str(totals.discount), "total": str(totals.total),
        "total_words": totals.words, "freight_allowed": totals.freight_allowed,
        "insurance_allowed": totals.insurance_allowed,
    }  # fmt: skip


# ------------------------------------------------------------------ one invoice
@router.post("/invoices", status_code=201)
async def create(
    body: InvoiceCreateIn, request: Request, member: AnyMember, session: DbSession, svc: Svc, key: IdemKey = None
) -> dict[str, Any]:  # fmt: skip
    ob.require_role(member, ic.WRITE_ROLES)
    await throttle_subject(svc, ratelimit.INVOICE_DRAFTS, member.user_id)

    async def produce() -> dict[str, Any]:
        inv = await ic.create_draft(session, svc.crypto, member, body)
        await ob.audit(session, request, member, "invoice.created", invoice_id=inv.id, doc_type=inv.doc_type)
        return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)

    return await ob.once(session, member, key, "invoices.create", produce, required=False)


@router.get("/invoices/{invoice_id}")
async def get_one(invoice_id: str, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    inv, side = await ic.load(session, invoice_id, member.company_id)
    if side == ic.CLIENT:
        await flow.mark_viewed(session, inv, member)
    return await ic.view(session, svc.crypto, inv, side, member.role)


@router.patch("/invoices/{invoice_id}")
async def patch(
    invoice_id: str, body: InvoicePatchIn, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_role(member, ic.WRITE_ROLES)
    await throttle_subject(svc, ratelimit.INVOICE_DRAFTS, member.user_id)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    inv = await ic.patch_draft(session, svc.crypto, member, inv, body)
    return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)


@router.delete("/invoices/{invoice_id}", status_code=204)
async def delete(invoice_id: str, member: AnyMember, session: DbSession) -> Response:
    await flow.delete_draft(session, member, invoice_id)
    return Response(status_code=204)


@router.get("/invoices/{invoice_id}/preview.pdf")
async def preview(invoice_id: str, member: AnyMember, session: DbSession, svc: Svc) -> Response:
    await throttle_subject(svc, ratelimit.INVOICE_CALCULATE, member.user_id)
    inv, _ = await ic.load(session, invoice_id, member.company_id)
    if inv.status == "draft":
        ob.require_role(member, ic.WRITE_ROLES)
        data = await flow.preview_pdf(svc, session, inv)
    elif inv.pdf_path:
        try:
            data = await svc.storage.get(DEAL_BUCKET, inv.pdf_path)
        except StorageUnavailable:
            raise not_found() from None
    else:
        raise not_found()
    return Response(
        data, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="invoice.pdf"'}
    )


@router.post("/invoices/{invoice_id}/send")
async def send(
    invoice_id: str, body: SendIn, request: Request, member: AnyMember, session: DbSession, svc: Svc, key: IdemKey = None
) -> dict[str, Any]:  # fmt: skip
    ob.require_role(member, ic.WRITE_ROLES)
    await throttle_subject(svc, ratelimit.INVOICE_SEND, member.company_id)

    async def produce() -> dict[str, Any]:
        out = await flow.send(session, svc, member, invoice_id, body)
        await ob.audit(session, request, member, "invoice.sent", invoice_id=invoice_id, number=out["number"])
        return out

    return await ob.once(session, member, key, f"invoices.send.{invoice_id}", produce)


@router.post("/invoices/{invoice_id}/resend")
async def resend(invoice_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    out = await flow.resend(session, svc, member, invoice_id)
    await ob.audit(session, request, member, "invoice.resent", invoice_id=invoice_id)
    return out


@router.post("/invoices/{invoice_id}/pdf-link")
async def pdf_link(invoice_id: str, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    await throttle_subject(svc, ratelimit.DOCUMENT_LINK_PER_USER, member.user_id)
    try:
        return await flow.pdf_link(session, svc, member, invoice_id)
    except StorageUnavailable:
        raise ob.conflict("STORAGE_UNAVAILABLE", "File storage is not available.", 503) from None


@router.post("/invoices/{invoice_id}/duplicate", status_code=201)
async def duplicate(invoice_id: str, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    return await flow.duplicate(session, svc, member, invoice_id)


@router.post("/invoices/{invoice_id}/accept")
async def accept(invoice_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    out = await flow.accept(session, svc, member, invoice_id)
    await ob.audit(session, request, member, "invoice.accepted", invoice_id=invoice_id)
    return out


@router.post("/invoices/{invoice_id}/mark-paid")
async def mark_paid(
    invoice_id: str, body: MarkPaidIn, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    out = await flow.mark_paid(session, svc, member, invoice_id, body)
    await ob.audit(session, request, member, "invoice.paid", invoice_id=invoice_id)
    return out


@router.post("/invoices/{invoice_id}/void")
async def void(
    invoice_id: str, body: VoidIn, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    out = await flow.void(session, svc, member, invoice_id, body.reason)
    await ob.audit(session, request, member, "invoice.voided", invoice_id=invoice_id)
    return out


@router.post("/invoices/{invoice_id}/credit-note", status_code=201)
async def credit_note(
    invoice_id: str, body: CreditNoteIn, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    out = await flow.create_credit_note(session, svc, member, invoice_id, body)
    await ob.audit(session, request, member, "invoice.credit_note_created", invoice_id=invoice_id)
    return out


@router.get("/invoices/{invoice_id}/events")
async def events(invoice_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    inv, _ = await ic.load(session, invoice_id, member.company_id)
    rows = (
        await session.execute(
            select(InvoiceEvent).where(InvoiceEvent.invoice_id == inv.id).order_by(InvoiceEvent.at, InvoiceEvent.id)
        )
    ).scalars()
    return {"items": [{"kind": e.kind, "at": e.at, "meta": e.meta} for e in rows]}


# ------------------------------------------------------------------ settings and brand assets
async def _settings_out(session: DbSession, member: AnyMember) -> dict[str, Any]:
    row = await ic.settings_of(session, member.company_id)
    plan = await ent.plan_of(session, member.company_id)
    body = InvoiceSettingsIn()
    data = {k: getattr(row, k) for k in InvoiceSettingsIn.model_fields} if row else body.model_dump()
    return {**data, "features": plan.features, "assets": await brand_core.list_assets(session, member.company_id)}


@router.get("/invoice-settings")
async def get_settings(member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_role(member, ic.WRITE_ROLES)
    return await _settings_out(session, member)


@router.put("/invoice-settings")
async def put_settings(
    body: InvoiceSettingsIn, request: Request, member: AnyMember, session: DbSession
) -> dict[str, Any]:
    ob.require_admin(member)
    plan = await ent.plan_of(session, member.company_id)
    if body.default_template not in plan.features.get("templates", ["classic"]):
        raise AppError("PLAN_FEATURE", "This template is not part of your plan.", 403, extra={"feature": "templates"})
    for needs, wanted in (
        ("accent", body.accent_color),
        ("signature", body.show_signature or None),
        ("footer", body.footer_text),
    ):
        if wanted and not plan.features.get(needs):
            raise AppError("PLAN_FEATURE", "This is not part of your plan.", 403, extra={"feature": needs})
    row = await ic.settings_of(session, member.company_id)
    if row is None:
        row = InvoiceSettings(company_id=member.company_id)
        session.add(row)
    for name in InvoiceSettingsIn.model_fields:
        setattr(row, name, getattr(body, name))
    row.updated_at = datetime.now(UTC)
    await session.flush()
    await ob.audit(session, request, member, "invoice.settings_changed")
    return await _settings_out(session, member)


@router.put("/brand-assets/{kind}")
async def put_asset(
    kind: Literal["logo", "signature", "stamp"], file: UploadFile, member: AnyMember, session: DbSession, svc: Svc
) -> dict[str, Any]:
    ob.require_admin(member)
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, member.user_id)
    data = await media.read_limited(file, brand_core.MAX_BYTES)
    await brand_core.save(session, svc, member.company_id, kind, data)
    return {"assets": await brand_core.list_assets(session, member.company_id)}


@router.delete("/brand-assets/{kind}", status_code=204)
async def delete_asset(
    kind: Literal["logo", "signature", "stamp"], member: AnyMember, session: DbSession, svc: Svc
) -> Response:
    ob.require_admin(member)
    await brand_core.remove(session, svc, member.company_id, kind)
    return Response(status_code=204)


# ------------------------------------------------------------------ public verification
@public.get("/invoice-verify/{token}")
async def verify(
    token: Annotated[str, Path(min_length=22, max_length=22, pattern="^[A-Za-z0-9_-]+$")],
    request: Request,
    session: DbSession,
    svc: Svc,
) -> dict[str, Any]:
    """Answers whether this document is genuine: a few facts only, never items, bank details or the buyer."""
    await throttle_subject(svc, ratelimit.VERIFY_LOOKUP, client_ip(request) or "unknown")
    inv = (
        await session.execute(select(Invoice).where(Invoice.verify_token_hash == sha256_hex(token)))
    ).scalar_one_or_none()
    if inv is None:
        raise not_found()
    seller = (await session.execute(select(Company.legal_name).where(Company.id == inv.company_id))).scalar_one()
    return {
        "valid": inv.status != "void", "status": inv.status, "doc_type": inv.doc_type, "number": inv.number,
        "seller_name": seller, "issue_date": inv.issue_date, "currency": inv.currency,
        "total": str(inv.total), "pdf_sha256": inv.pdf_sha256,
    }  # fmt: skip

"""Shared RFQ rules: who may touch an RFQ, publish checks, matching and the response shape (doc sections 3 and 4)."""

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import Request
from sqlalchemy import func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.accounts import write_audit
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m2 import Category, CertificationType, StoreProfile
from saudaro_api.models_m3 import Quotation, Rfq, RfqAttachment, RfqEvent
from saudaro_api.schemas_m3 import AttachmentOut, EventOut, NamedOut, RfqOut

MAX_DUE_DAYS = 60
MAX_DELIVERY_YEARS = 2
MAX_OPEN_RFQS = 50
MAX_ATTACHMENTS = 8
MAX_INVITES = 50
NEW_COMPANY_DAYS = 7
LIVE_QUOTE = ("sent", "revised", "accepted")
REQUIRED = ("product_name", "category", "quantity", "unit", "incoterm", "dest_country", "quotes_due_at", "delivery_by")
PUBLIC_VISIBILITY = "verified"


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def field_errors(errors: list[dict[str, str]], code: str = "VALIDATION_FAILED", status: int = 422) -> AppError:
    return AppError(code, "Some fields are invalid.", status, extra={"field_errors": errors})


def uuid_or_404(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise not_found() from None


def link_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_link_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, link_hash(token)


async def is_new_company(session: AsyncSession, company_id: str) -> bool:
    created = (await session.execute(select(Company.created_at).where(Company.id == company_id))).scalar_one()
    return created > datetime.now(UTC) - timedelta(days=NEW_COMPANY_DAYS)


async def require_buyer_company(session: AsyncSession, member: Member) -> None:
    kind = (await session.execute(select(Company.kind).where(Company.id == member.company_id))).scalar_one()
    if kind == "exporter":
        raise AppError("FORBIDDEN", "Your company type cannot post RFQs.", 403)


async def own_rfq(session: AsyncSession, member: Member, rfq_id: str, *, lock: bool = False) -> Rfq:
    """An RFQ of the caller's company. Another company's id answers 404."""
    stmt = select(Rfq).where(Rfq.id == uuid_or_404(rfq_id), Rfq.buyer_company_id == member.company_id)
    if lock:
        stmt = stmt.with_for_update()
    rfq = (await session.execute(stmt)).scalar_one_or_none()
    if rfq is None:
        raise not_found()
    return rfq


async def add_event(
    session: AsyncSession, rfq_id: str, kind: str, actor: str | None = None, detail: dict[str, Any] | None = None
) -> None:
    await session.execute(
        insert(RfqEvent).values(rfq_id=rfq_id, kind=kind, actor_company_id=actor, detail=detail or {})
    )


async def quote_count(session: AsyncSession, rfq_id: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).where(Quotation.rfq_id == rfq_id, Quotation.status.in_(LIVE_QUOTE))
            )
        ).scalar_one()
    )


async def category_ids(session: AsyncSession, slug: str) -> tuple[str, list[str]] | None:
    """The category id and the ids of the category plus its children."""
    row = (
        await session.execute(select(Category.id).where(Category.slug == slug, Category.is_active.is_(True)))
    ).first()
    if row is None:
        return None
    ids = (await session.execute(select(Category.id).where(Category.parent_id == row.id))).scalars().all()
    return row.id, [row.id, *ids]


async def cert_ids(session: AsyncSession, codes: list[str]) -> list[str]:
    if not codes:
        return []
    return list(
        (await session.execute(select(CertificationType.id).where(CertificationType.code.in_(codes)))).scalars()
    )


async def cert_codes(session: AsyncSession, ids: list[str]) -> list[str]:
    if not ids:
        return []
    return list((await session.execute(select(CertificationType.code).where(CertificationType.id.in_(ids)))).scalars())


def check_dates(due: datetime | None, delivery: date | None, *, published_at: datetime | None) -> list[dict[str, str]]:
    """`quotes_due_at` is in the future and within 60 days of publish; delivery is after it and within 2 years."""
    now = datetime.now(UTC)
    errors: list[dict[str, str]] = []
    if due is not None:
        start = published_at or now
        if due <= now:
            errors.append({"field": "quotes_due_at", "message": "Choose a date in the future."})
        elif due > start + timedelta(days=MAX_DUE_DAYS):
            errors.append({"field": "quotes_due_at", "message": "Quotes can stay open for 60 days at most."})
    if delivery is not None:
        if due is not None and delivery <= due.date():
            errors.append({"field": "delivery_by", "message": "Delivery must be after the quotation deadline."})
        if delivery > now.date() + timedelta(days=365 * MAX_DELIVERY_YEARS):
            errors.append({"field": "delivery_by", "message": "Choose a date within 2 years."})
    return errors


def missing_for_publish(rfq: Rfq, category_set: bool) -> list[dict[str, str]]:
    """Required fields still empty, named one by one so the form can point at them."""
    have = {
        "product_name": rfq.product_name,
        "category": category_set or None,
        "quantity": rfq.quantity,
        "unit": rfq.unit,
        "incoterm": rfq.incoterm,
        "dest_country": rfq.dest_country,
        "quotes_due_at": rfq.quotes_due_at,
        "delivery_by": rfq.delivery_by,
    }
    return [{"field": f, "message": "This is required."} for f in REQUIRED if not have[f]]


async def rfq_view(
    session: AsyncSession, rfq: Rfq, *, private_link: str | None = None, with_events: bool = True
) -> RfqOut:
    category = None
    if rfq.category_id:
        row = (
            await session.execute(select(Category.slug, Category.name).where(Category.id == rfq.category_id))
        ).first()
        category = NamedOut(slug=row.slug, name=row.name) if row else None
    attachments = (
        (
            await session.execute(
                select(RfqAttachment).where(RfqAttachment.rfq_id == rfq.id).order_by(RfqAttachment.created_at)
            )
        )
        .scalars()
        .all()
    )
    events: list[RfqEvent] = []
    if with_events:
        found = await session.execute(
            select(RfqEvent).where(RfqEvent.rfq_id == rfq.id).order_by(RfqEvent.id.desc()).limit(50)
        )
        events = list(found.scalars())
    return RfqOut(
        id=rfq.id,
        number=rfq.number,
        status=rfq.status,
        product_name=rfq.product_name,
        category=category,
        hs_code=rfq.hs_code,
        specs=rfq.specs,
        quantity=rfq.quantity,
        unit=rfq.unit,
        target_price=rfq.target_price,
        target_currency=rfq.target_currency,
        target_visible=rfq.target_visible,
        quotes_due_at=rfq.quotes_due_at,
        delivery_by=rfq.delivery_by,
        sample_pref=rfq.sample_pref,
        incoterm=rfq.incoterm,
        payment_terms=rfq.payment_terms,
        dest_country=rfq.dest_country,
        dest_port=rfq.dest_port,
        packaging=list(rfq.packaging or []),
        visibility=rfq.visibility,
        required_certs=await cert_codes(session, list(rfq.required_cert_ids or [])),
        supplier_country=rfq.supplier_country,
        min_supplier_years=rfq.min_supplier_years,
        billing_name=rfq.billing_name,
        tax_no_set=rfq.tax_no_enc is not None,
        billing_address=rfq.billing_address,
        invoice_currency=rfq.invoice_currency,
        invoice_prefs=dict(rfq.invoice_prefs or {}),
        published_at=rfq.published_at,
        closed_at=rfq.closed_at,
        quote_count=await quote_count(session, rfq.id),
        attachments=[AttachmentOut(id=a.id, name=a.name, mime=a.mime, size_bytes=a.size_bytes) for a in attachments],
        events=[EventOut(kind=e.kind, detail=e.detail, created_at=e.created_at) for e in events],
        private_link=private_link,
        created_at=rfq.created_at,
    )


# ------------------------------------------------------------------ matching
_MATCH_SQL = """
SELECT sp.company_id AS company_id,
       (CASE WHEN CAST(:has_cat AS boolean) THEN 10 ELSE 0 END)
       + (c.verification_level * 5)
       + (coalesce(ss.response_rate, 0) * 10)
       + (cardinality(CAST(:certs AS uuid[])) * 5) AS score
FROM app.store_profiles sp
JOIN app.companies c ON c.id = sp.company_id
LEFT JOIN app.store_stats ss ON ss.company_id = sp.company_id
WHERE sp.status = 'published'
  AND sp.company_id <> CAST(:buyer AS uuid)
  AND EXISTS (
    SELECT 1 FROM app.products p
    WHERE p.company_id = sp.company_id AND p.status = 'published' AND p.removed_at IS NULL
      AND (NOT CAST(:has_cat AS boolean) OR p.category_id = ANY(CAST(:cats AS uuid[])))
  )
  AND (CAST(:visibility AS text) <> 'verified' OR c.verification_level >= 2)
  AND (CAST(:visibility AS text) <> 'invited' OR sp.company_id = ANY(CAST(:invited AS uuid[])))
  AND (CAST(:country AS text) IS NULL OR sp.country = CAST(:country AS text))
  AND (CAST(:years AS int) IS NULL OR c.created_at <= now() - make_interval(years => CAST(:years AS int)))
  AND NOT EXISTS (
    SELECT 1 FROM unnest(CAST(:certs AS uuid[])) AS need(id)
    WHERE NOT EXISTS (
      SELECT 1 FROM app.store_certificates sc
      WHERE sc.company_id = sp.company_id AND sc.certification_type_id = need.id
        AND sc.status = 'checked' AND sc.valid_to >= current_date
    )
  )
ORDER BY score DESC, sp.company_id
"""


async def find_matches(
    session: AsyncSession,
    *,
    buyer_company_id: str,
    category_slug_ids: list[str] | None,
    visibility: str,
    cert_id_list: list[str],
    country: str | None,
    years: int | None,
    invited: list[str],
) -> list[tuple[str, Decimal]]:
    """Stores that fit the RFQ, best first. Payment never changes the order. `private_link` matches nobody."""
    if visibility == "private_link":
        return []
    rows = await session.execute(
        text(_MATCH_SQL).bindparams(),
        {
            "has_cat": bool(category_slug_ids),
            "cats": category_slug_ids or [],
            "buyer": buyer_company_id,
            "visibility": visibility,
            "invited": invited,
            "country": country,
            "years": years,
            "certs": cert_id_list,
        },
    )
    return [(r.company_id, Decimal(str(r.score))) for r in rows]


async def invited_ids(session: AsyncSession, rfq_id: str) -> list[str]:
    from saudaro_api.models_m3 import RfqInvite

    return list((await session.execute(select(RfqInvite.store_company_id).where(RfqInvite.rfq_id == rfq_id))).scalars())


async def store_name(session: AsyncSession, company_id: str) -> str | None:
    return (
        await session.execute(select(StoreProfile.display_name).where(StoreProfile.company_id == company_id))
    ).scalar_one_or_none()


async def audit_as(
    session: AsyncSession, request: Request, member: Member, action: str, metadata: dict[str, Any] | None = None
) -> None:
    await write_audit(session, request, action, actor=member.user_id, company_id=member.company_id, metadata=metadata)

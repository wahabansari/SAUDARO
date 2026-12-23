"""Quotation helpers: the response shape, buyer-facing tags and the checks against the RFQ (doc section 4)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.models import Company
from saudaro_api.models_chat import Thread
from saudaro_api.models_m2 import CertificationType, StoreCertificate, StoreProfile, StoreStats
from saudaro_api.models_m3 import Quotation, Rfq
from saudaro_api.schemas_m3 import QuoteOut, StoreMini

PRICE_RANGE_FACTOR = 50
QTY_FACTOR = 100
MIN_VALID = timedelta(hours=1)
MAX_VALID = timedelta(days=90)


async def store_mini(session: AsyncSession, company_id: str) -> StoreMini | None:
    row = (
        await session.execute(
            select(
                StoreProfile.slug,
                StoreProfile.display_name,
                StoreProfile.city,
                StoreProfile.country,
                Company.verification_level,
                StoreStats.rating_avg,
                StoreStats.response_rate,
                StoreStats.on_time_rate,
            )
            .join(Company, Company.id == StoreProfile.company_id)
            .outerjoin(StoreStats, StoreStats.company_id == StoreProfile.company_id)
            .where(StoreProfile.company_id == company_id)
        )
    ).first()
    if row is None:
        return None
    return StoreMini(
        slug=row.slug,
        name=row.display_name,
        city=row.city,
        country=row.country,
        level=row.verification_level,
        rating_avg=row.rating_avg,
        response_rate=row.response_rate,
        on_time_rate=row.on_time_rate,
    )


async def store_certificates(session: AsyncSession, company_id: str) -> list[str]:
    """Names of the checked, unexpired certificates."""
    rows = await session.execute(
        select(CertificationType.name)
        .join(StoreCertificate, StoreCertificate.certification_type_id == CertificationType.id)
        .where(
            StoreCertificate.company_id == company_id,
            StoreCertificate.status == "checked",
            StoreCertificate.valid_to >= datetime.now(UTC).date(),
        )
    )
    return sorted(set(rows.scalars()))


async def thread_id_of(session: AsyncSession, rfq_id: str, seller_company_id: str) -> str | None:
    """The negotiation thread this quotation opened (one per RFQ and store)."""
    return (
        await session.execute(
            select(Thread.id).where(Thread.rfq_id == rfq_id, Thread.seller_company_id == seller_company_id)
        )
    ).scalar_one_or_none()


async def quote_out(
    session: AsyncSession, q: Quotation, *, with_store: bool = False, thread_id: str | None = None
) -> QuoteOut:
    thread_id = thread_id or await thread_id_of(session, q.rfq_id, q.seller_company_id)
    return QuoteOut(
        id=q.id,
        rfq_id=q.rfq_id,
        status=q.status,
        version=q.version,
        price=q.price,
        currency=q.currency,
        qty_available=q.qty_available,
        unit=q.unit,
        incoterm=q.incoterm,
        port=q.port,
        payment_terms=q.payment_terms,
        lead_time_days=q.lead_time_days,
        moq=q.moq,
        sample_policy=q.sample_policy,
        valid_until=q.valid_until,
        note=q.note,
        has_file=q.file_path is not None,
        created_at=q.created_at,
        updated_at=q.updated_at,
        thread_id=thread_id,
        store=await store_mini(session, q.seller_company_id) if with_store else None,
    )


def tag_quotes(items: list[QuoteOut]) -> None:
    """Computed on the server: lowest price (same currency only), fastest, top rated. A tie keeps every tied quote."""
    if len(items) < 2:
        return
    currencies = {i.currency for i in items}
    if len(currencies) == 1:
        low = min(i.price for i in items)
        for i in items:
            if i.price == low:
                i.tags.append("lowest_price")
    leads = [i.lead_time_days for i in items if i.lead_time_days is not None]
    if leads:
        for i in items:
            if i.lead_time_days == min(leads):
                i.tags.append("fastest")
    rated = [i.store.rating_avg for i in items if i.store and i.store.rating_avg is not None]
    if rated:
        for i in items:
            if i.store and i.store.rating_avg == max(rated):
                i.tags.append("top_rated")


def out_of_range(rfq: Rfq, price: Decimal, currency: str, qty: Decimal) -> list[str]:
    """Reasons a quotation looks mistyped. Empty means fine. A far price is the buyer's call, but 50 times is a typo."""
    problems: list[str] = []
    if (
        rfq.target_price is not None
        and rfq.target_currency == currency
        and (price > rfq.target_price * PRICE_RANGE_FACTOR or price < rfq.target_price / PRICE_RANGE_FACTOR)
    ):
        problems.append("price")
    if rfq.quantity is not None and qty > rfq.quantity * QTY_FACTOR:
        problems.append("qty_available")
    return problems


def valid_until_ok(valid_until: datetime) -> bool:
    now = datetime.now(UTC)
    return now + MIN_VALID <= valid_until <= now + MAX_VALID

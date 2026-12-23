"""Public store directory, store page, reviews and the deal passport (doc section 6)."""

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.access import DetailViewer, ListViewer, Viewer
from saudaro_api.deps import DbSession, Svc
from saudaro_api.models import Company
from saudaro_api.models_m2 import (
    CertificationType,
    DealRecord,
    PublicStore,
    Review,
    StoreCertificate,
    StoreStats,
    VerificationEvent,
)
from saudaro_api.models_orders import ReviewReply
from saudaro_api.presenters import store_card, years_since
from saudaro_api.routers.browse import not_found, search_products, signer_of
from saudaro_api.schemas_m2 import (
    ProductPage,
    ReviewOut,
    ReviewPage,
    StoreCertOut,
    StoreDetail,
    StorePage,
    StoreStatsOut,
)
from saudaro_api.search import (
    ProductFilters,
    StoreFilters,
    category_ids,
    check_depth,
    cursor_for,
    store_select,
)

router = APIRouter(prefix="/v1/stores", tags=["stores"])


async def public_store(session: AsyncSession, slug: str) -> Any:
    row = (await session.execute(select(*PublicStore.c).where(PublicStore.c.slug == slug))).first()
    if row is None:
        raise not_found()  # draft, suspended or unknown stores all answer the same
    return row


@router.get("", response_model=StorePage)
async def list_stores(
    filters: Annotated[StoreFilters, Query()], viewer: ListViewer, svc: Svc, session: DbSession
) -> StorePage:
    signer = signer_of(svc)
    cats = await category_ids(session, filters.category) if filters.category else None
    stmt, sort = store_select(filters, cats)
    query = filters.fingerprint()
    page = 1
    if filters.cursor:
        payload = signer.read(filters.cursor, query=query)
        page = int(payload["p"])
        check_depth(page, signed_in=viewer.is_authenticated)
        stmt = stmt.where(sort.after(payload))
    rows = (await session.execute(stmt.order_by(*sort.order_by()).limit(filters.limit + 1))).all()
    more = len(rows) > filters.limit
    rows = rows[: filters.limit]
    next_cursor = cursor_for(sort, rows[-1], signer, query, page) if more else None
    locked = False
    if next_cursor and not viewer.is_authenticated and page >= 5:
        next_cursor, locked = None, True
    return StorePage(items=[store_card(r, svc.storage) for r in rows], next_cursor=next_cursor, sign_in_for_more=locked)


@router.get("/{slug}", response_model=StoreDetail)
async def store_detail(slug: str, viewer: DetailViewer, svc: Svc, session: DbSession) -> StoreDetail:
    row = await public_store(session, slug)
    stats = (
        await session.execute(select(StoreStats).where(StoreStats.company_id == row.company_id))
    ).scalar_one_or_none()
    certs = (
        await session.execute(
            select(CertificationType.code, CertificationType.name, StoreCertificate.valid_to, StoreCertificate.status)
            .join(StoreCertificate, StoreCertificate.certification_type_id == CertificationType.id)
            .where(
                StoreCertificate.company_id == row.company_id,
                StoreCertificate.status.in_(("pending", "checked")),
                StoreCertificate.valid_to >= func.current_date(),
            )
            .order_by(CertificationType.name)
        )
    ).all()
    reviews = (
        await session.execute(
            select(func.count()).where(Review.seller_company_id == row.company_id, Review.status == "visible")
        )
    ).scalar_one()
    stats_out = StoreStatsOut.model_validate(stats, from_attributes=True) if stats else StoreStatsOut()
    return StoreDetail(
        slug=row.slug,
        name=row.display_name,
        city=row.city,
        country=row.country,
        about=row.about,
        main_products=row.main_products,
        logo=svc.storage.public_url(row.logo_path) if row.logo_path else None,
        cover=svc.storage.public_url(row.cover_path) if row.cover_path else None,
        level=row.level,
        verified_until=row.verified_until,
        supplier_type=row.supplier_type,
        years_on_saudaro=years_since(row.member_since),
        year_established=row.year_established,
        employees_band=row.employees_band,
        export_markets=list(row.export_markets),
        certificates=[
            StoreCertOut(code=c.code, name=c.name, valid_to=c.valid_to, checked=c.status == "checked") for c in certs
        ],
        stats=stats_out,
        product_count=int(row.product_count),
        review_count=int(reviews),
    )


@router.get("/{slug}/products", response_model=ProductPage)
async def store_products(
    slug: str, filters: Annotated[ProductFilters, Query()], viewer: ListViewer, svc: Svc, session: DbSession
) -> ProductPage:
    row = await public_store(session, slug)
    return await search_products(session, svc, viewer, filters, company_id=row.company_id)


# ------------------------------------------------------------------ reviews
def _month(moment: datetime) -> str:
    return moment.strftime("%B %Y")


@router.get("/{slug}/reviews", response_model=ReviewPage)
async def store_reviews(
    slug: str,
    viewer: DetailViewer,
    svc: Svc,
    session: DbSession,
    cursor: Annotated[str | None, Query(max_length=800)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ReviewPage:
    row = await public_store(session, slug)
    company = row.company_id
    visible = (Review.seller_company_id == company, Review.status == "visible")
    breakdown_rows = (
        await session.execute(
            select(Review.rating_overall, func.count()).where(*visible).group_by(Review.rating_overall)
        )
    ).all()
    breakdown = {str(n): 0 for n in (5, 4, 3, 2, 1)}
    for score, n in breakdown_rows:
        breakdown[str(score)] = n
    count = sum(breakdown.values())
    average = Decimal(sum(int(k) * v for k, v in breakdown.items())) / count if count else None
    signer = signer_of(svc)
    stmt = (
        select(
            Review.id,
            Review.reviewer_label,
            Review.rating_overall,
            Review.body,
            Review.title,
            Review.would_order_again,
            Review.created_at,
            Company.country,
            ReviewReply.body.label("reply"),
            ReviewReply.created_at.label("reply_at"),
        )
        .outerjoin(Company, Company.id == Review.reviewer_company_id)
        .outerjoin(ReviewReply, ReviewReply.review_id == Review.id)
        .where(*visible)
    )
    page = 1
    if cursor:
        payload = signer.read(cursor, query=f"reviews:{company}")
        page = int(payload["p"])
        check_depth(page, signed_in=viewer.is_authenticated)
        stmt = stmt.where(
            (Review.created_at, Review.id) < (datetime.fromisoformat(payload["k"][0]), payload["id"])  # type: ignore[arg-type]
        )
    rows = (await session.execute(stmt.order_by(Review.created_at.desc(), Review.id.desc()).limit(limit + 1))).all()
    more = len(rows) > limit
    rows = rows[:limit]
    token = (
        signer.make(
            {"k": [rows[-1].created_at.isoformat()], "id": rows[-1].id, "p": page + 1}, query=f"reviews:{company}"
        )
        if more
        else None
    )
    return ReviewPage(
        breakdown=breakdown,
        average=average.quantize(Decimal("0.1")) if average is not None else None,
        count=count,
        items=[
            ReviewOut(
                author=r.reviewer_label,
                country=r.country,
                month=_month(r.created_at),
                rating=r.rating_overall,
                text=r.body,
                title=r.title,
                would_order_again=r.would_order_again,
                reply=r.reply,
                reply_month=_month(r.reply_at) if r.reply_at else None,
            )
            for r in rows
        ],
        next_cursor=token,
    )


# ------------------------------------------------------------------ the deal passport
def passport_number(company_id: str) -> str:
    return "SD-" + hashlib.sha256(company_id.encode()).hexdigest()[:10].upper()


def _last_twelve_months(now: datetime) -> list[str]:
    months: list[str] = []
    year, month = now.year, now.month
    for _ in range(12):
        months.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(months))


@router.get("/{slug}/passport")
async def store_passport(slug: str, viewer: DetailViewer, session: DbSession) -> dict[str, Any]:
    """Built from completed deals only. With no deals yet every counter is null and the lists are empty."""
    row = await public_store(session, slug)
    return await build_passport(session, row, viewer)


async def build_passport(session: AsyncSession, row: Any, viewer: Viewer) -> dict[str, Any]:
    company = row.company_id
    stats = (await session.execute(select(StoreStats).where(StoreStats.company_id == company))).scalar_one_or_none()
    month_key = func.to_char(DealRecord.completed_at, "YYYY-MM")
    per_month = dict(
        (
            await session.execute(
                select(month_key, func.count())
                .where(
                    DealRecord.seller_company_id == company,
                    DealRecord.outcome != "cancelled",
                    DealRecord.completed_at >= func.now() - func.make_interval(0, 12),
                )
                .group_by(month_key)
            )
        ).all()
    )
    deals = (
        (
            await session.execute(
                select(DealRecord)
                .where(DealRecord.seller_company_id == company, DealRecord.outcome != "cancelled")
                .order_by(DealRecord.completed_at.desc())
                .limit(10)
            )
        )
        .scalars()
        .all()
    )
    ratings = (
        await session.execute(
            select(
                func.round(func.avg(Review.rating_quality), 1),
                func.round(func.avg(Review.rating_as_described), 1),
                func.round(func.avg(Review.rating_communication), 1),
                func.round(func.avg(Review.rating_shipping), 1),
            ).where(Review.seller_company_id == company, Review.status == "visible")
        )
    ).one()
    timeline = (
        await session.execute(
            select(
                VerificationEvent.level_from,
                VerificationEvent.level_to,
                VerificationEvent.reason,
                VerificationEvent.created_at,
            )
            .where(VerificationEvent.company_id == company)
            .order_by(VerificationEvent.created_at)
        )
    ).all()
    now = datetime.now(UTC)
    return {
        "passport_number": passport_number(company),
        "store": {"slug": row.slug, "name": row.display_name, "level": row.level, "verified_until": row.verified_until},
        "counters": {
            "deals_completed": stats.deals_completed if stats else None,
            "on_time_rate": stats.on_time_rate if stats else None,
            "response_rate": stats.response_rate if stats else None,
            "dispute_rate": stats.dispute_rate if stats else None,
            "repeat_buyer_rate": stats.repeat_buyer_rate if stats else None,
        },
        "deals_per_month": [{"month": m, "count": per_month.get(m, 0)} for m in _last_twelve_months(now)],
        "last_deals": [
            {
                # The exact buyer country is shown to signed-in readers only.
                "country": d.buyer_country if viewer.is_authenticated else None,
                "buyer": d.buyer_label if viewer.is_authenticated else None,
                "product": d.product_title,
                "value_band": d.value_band,
                "delivery": d.delivery_result,
                "days_late": d.days_late,
                "outcome": d.outcome,
                "month": d.completed_at.strftime("%Y-%m"),
            }
            for d in deals
        ],
        "category_ratings": {
            "quality": ratings[0],
            "as_described": ratings[1],
            "communication": ratings[2],
            "shipping": ratings[3],
        },
        "verification_timeline": [
            {"from": t.level_from, "to": t.level_to, "reason": t.reason, "date": t.created_at.date()} for t in timeline
        ],
        "empty": not deals,
    }

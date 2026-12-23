"""Public browsing (guest or signed in): categories, home, product list and detail (doc section 6)."""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.access import DetailViewer, ListViewer, Viewer
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import FxRate
from saudaro_api.models_m2 import (
    Category,
    CertificationType,
    PriceTier,
    Product,
    ProductCertification,
    ProductDocument,
    ProductFaq,
    ProductImage,
    ProductSpec,
    PublicProduct,
    PublicStore,
    Review,
    StoreCertificate,
)
from saudaro_api.models_m3 import Rfq
from saudaro_api.paging import CursorSigner
from saudaro_api.presenters import image_urls, lead_days, product_card
from saudaro_api.schemas_m2 import (
    CardStore,
    CategoryDetail,
    CategoryOut,
    CertBadge,
    DocumentOut,
    FaqOut,
    HomeOut,
    MarketSummary,
    Moq,
    NamedSlug,
    PriceOut,
    ProductCard,
    ProductDetail,
    ProductPage,
    RatingSummary,
    SpecOut,
    TierOut,
    TradeOut,
)
from saudaro_api.search import (
    ProductFilters,
    category_ids,
    check_depth,
    cursor_for,
    facet_counts,
    fx_rate_for,
    products_select,
)
from saudaro_api.verification_rules import LEVELS_PAYLOAD

router = APIRouter(prefix="/v1", tags=["browse"])
MIN_FOR_SUMMARY = 5
TYPO_MIN_SIMILARITY = 0.3


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def signer_of(svc: Svc) -> CursorSigner:
    return CursorSigner(svc.settings.field_enc_keys.get_secret_value())


# ------------------------------------------------------------------ categories and home
async def _category_tree(session: AsyncSession) -> list[CategoryOut]:
    counts = dict(
        (
            await session.execute(
                select(PublicProduct.c.category_id, func.count()).group_by(PublicProduct.c.category_id)
            )
        ).all()
    )
    rows = (
        await session.execute(
            select(Category.id, Category.parent_id, Category.slug, Category.name)
            .where(Category.is_active.is_(True))
            .order_by(Category.sort_order, Category.name)
        )
    ).all()
    kids: dict[str, list[CategoryOut]] = {}
    for r in rows:
        if r.parent_id:
            kids.setdefault(r.parent_id, []).append(
                CategoryOut(slug=r.slug, name=r.name, product_count=int(counts.get(r.id, 0)))
            )
    tree = []
    for r in rows:
        if r.parent_id is None:
            children = kids.get(r.id, [])
            total = int(counts.get(r.id, 0)) + sum(c.product_count for c in children)
            tree.append(CategoryOut(slug=r.slug, name=r.name, product_count=total, children=children))
    return tree


@router.get("/categories", response_model=list[CategoryOut])
async def categories(request: Request, viewer: ListViewer, session: DbSession) -> list[CategoryOut]:
    cache = request.app.state.cache_long
    if "tree" not in cache:
        cache["tree"] = await _category_tree(session)
    tree: list[CategoryOut] = cache["tree"]
    return tree


def _pcts(column: Any) -> tuple[Any, Any]:
    return func.percentile_cont(0.1).within_group(column), func.percentile_cont(0.9).within_group(column)


async def _market_summary(session: AsyncSession, ids: list[str], origin: str | None) -> MarketSummary | None:
    p = PublicProduct
    src = func.coalesce(FxRate.rate, 1)
    usd = func.nullif(func.coalesce(p.c.price_min, 0), 0) / src
    where = [p.c.category_id.in_(ids)] + ([p.c.origin_country == origin] if origin else [])
    base = p.outerjoin(FxRate, FxRate.quote == p.c.price_currency)
    low, high = _pcts(usd)
    lead_low, lead_high = _pcts(p.c.lead_time_max_days)
    head = (
        await session.execute(
            select(
                func.count(),
                low,
                high,
                lead_low,
                lead_high,
                func.count(func.distinct(p.c.company_id)).filter(p.c.store_level >= 2),
            )
            .select_from(base)
            .where(*where)
        )
    ).one()
    if head[0] < MIN_FOR_SUMMARY:  # one seller must not be readable out of an average
        return None
    unit = (
        await session.execute(
            select(p.c.moq_unit)
            .where(*where, p.c.moq_unit.is_not(None))
            .group_by(p.c.moq_unit)
            .order_by(func.count().desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    moq: dict[str, Any] | None = None
    if unit:
        m_low, m_high = _pcts(p.c.moq_qty)
        m = (await session.execute(select(m_low, m_high).where(*where, p.c.moq_unit == unit))).one()
        moq = {"unit": unit, "low": _round(m[0]), "high": _round(m[1])}
    ports = (
        (
            await session.execute(
                select(p.c.loading_port)
                .where(*where, p.c.loading_port.is_not(None))
                .group_by(p.c.loading_port)
                .order_by(func.count().desc(), p.c.loading_port)
                .limit(5)
            )
        )
        .scalars()
        .all()
    )
    return MarketSummary(
        products=head[0],
        price_usd=[_round(head[1]), _round(head[2])],
        moq=moq,
        ports=list(ports),
        lead_time_days=[_whole(head[3]), _whole(head[4])],
        verified_exporters=head[5],
    )


def _round(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"))


def _whole(value: Any) -> int | None:
    return None if value is None else round(float(value))


@router.get("/categories/{slug}", response_model=CategoryDetail)
async def category_detail(
    slug: str,
    viewer: DetailViewer,
    session: DbSession,
    origin: Annotated[str | None, Query(pattern=r"^[A-Z]{2}$")] = None,
) -> CategoryDetail:
    row = (
        await session.execute(
            select(Category.id, Category.slug, Category.name, Category.parent_id).where(
                Category.slug == slug, Category.is_active.is_(True)
            )
        )
    ).first()
    if row is None:
        raise not_found()
    parent = None
    if row.parent_id:
        parent_row = (
            await session.execute(select(Category.slug, Category.name).where(Category.id == row.parent_id))
        ).one()
        parent = NamedSlug(slug=parent_row.slug, name=parent_row.name)
    tree = await _category_tree(session)
    children = next((c.children for c in tree if c.slug == slug), [])
    ids = await category_ids(session, slug)
    return CategoryDetail(
        slug=row.slug,
        name=row.name,
        parent=parent,
        children=children,
        market_summary=await _market_summary(session, ids, origin),
    )


@router.get("/home", response_model=HomeOut)
async def home(request: Request, viewer: ListViewer, svc: Svc, session: DbSession) -> HomeOut:
    cache = request.app.state.cache_short
    if "home" not in cache:
        stmt, _ = products_select(ProductFilters(), None, Decimal(1))
        featured = (
            await session.execute(
                stmt.order_by(PublicProduct.c.store_level.desc(), PublicProduct.c.published_at.desc()).limit(12)
            )
        ).all()
        tree = sorted(await _category_tree(session), key=lambda c: -c.product_count)[:8]
        stores, countries = (
            await session.execute(select(func.count(), func.count(func.distinct(PublicStore.c.country))))
        ).one()
        open_rfqs = await session.scalar(
            select(func.count())
            .select_from(Rfq)
            .where(Rfq.status == "open", Rfq.visibility == "verified", Rfq.number.is_not(None))
        )
        cache["home"] = HomeOut(
            featured=[product_card(r, svc.storage) for r in featured],
            categories=tree,
            totals={
                "stores": stores,
                "countries": countries,
                "open_rfqs": open_rfqs or 0,
                "median_first_quote_hours": None,
            },
        )
    out: HomeOut = cache["home"]
    return out


@router.get("/verification/levels")
async def verification_levels(request: Request, viewer: ListViewer) -> dict[str, Any]:
    return LEVELS_PAYLOAD


# ------------------------------------------------------------------ product list
async def search_products(
    session: AsyncSession, svc: Svc, viewer: Viewer, f: ProductFilters, *, company_id: str | None = None
) -> ProductPage:
    signer = signer_of(svc)
    cats = await category_ids(session, f.category) if f.category else None
    dst = await fx_rate_for(session, f.currency) if f.currency else Decimal(1)
    stmt, sort = products_select(f, cats, dst)
    if company_id:
        stmt = stmt.where(PublicProduct.c.company_id == company_id)
    query = f"{f.fingerprint()}:{company_id or '-'}"
    page = 1
    if f.cursor:
        payload = signer.read(f.cursor, query=query)
        page = int(payload["p"])
        check_depth(page, signed_in=viewer.is_authenticated)
        stmt = stmt.where(sort.after(payload))
    rows = (await session.execute(stmt.order_by(*sort.order_by()).limit(f.limit + 1))).all()
    more = len(rows) > f.limit
    rows = rows[: f.limit]
    items = [product_card(r, svc.storage) for r in rows]
    next_cursor = cursor_for(sort, rows[-1], signer, query, page) if more else None
    locked = False
    if next_cursor and not viewer.is_authenticated and page >= 5:
        next_cursor, locked = None, True
    if f.q and not f.cursor and len(items) < 5:
        items.extend(await _typo_pass(session, svc, f, cats, dst, company_id, {i.id for i in items}))
    facets = await facet_counts(session, f, cats, dst) if f.facets and not f.cursor else None
    return ProductPage(items=items, facets=facets, next_cursor=next_cursor, sign_in_for_more=locked)


async def _typo_pass(
    session: AsyncSession,
    svc: Svc,
    f: ProductFilters,
    cats: list[str] | None,
    dst: Decimal,
    company_id: str | None,
    seen: set[str],
) -> list[ProductCard]:
    """Fewer than 5 text matches: also take titles that are close in spelling ("basmatti")."""
    stmt, _ = products_select(f.model_copy(update={"q": None, "sort": "newest"}), cats, dst)
    stmt = stmt.where(func.app.word_similarity(f.q, PublicProduct.c.title) > TYPO_MIN_SIMILARITY)
    if company_id:
        stmt = stmt.where(PublicProduct.c.company_id == company_id)
    stmt = stmt.order_by(func.app.word_similarity(f.q, PublicProduct.c.title).desc(), PublicProduct.c.id).limit(f.limit)
    rows = (await session.execute(stmt)).all()
    return [product_card(r, svc.storage) for r in rows if r.id not in seen]


@router.get("/products", response_model=ProductPage)
async def list_products(
    filters: Annotated[ProductFilters, Query()], viewer: ListViewer, svc: Svc, session: DbSession
) -> ProductPage:
    return await search_products(session, svc, viewer, filters)


# ------------------------------------------------------------------ product detail
async def public_product_row(session: AsyncSession, store_slug: str, product_slug: str) -> Any:
    row = (
        await session.execute(
            select(*PublicProduct.c).where(
                PublicProduct.c.store_slug == store_slug, PublicProduct.c.slug == product_slug
            )
        )
    ).first()
    if row is None:
        raise not_found()  # a draft, hidden or removed item answers exactly like one that never existed
    return row


async def _tiers(session: AsyncSession, product_id: str) -> list[TierOut]:
    rows = (
        await session.execute(
            select(PriceTier.min_qty, PriceTier.max_qty, PriceTier.unit_price)
            .where(PriceTier.product_id == product_id)
            .order_by(PriceTier.min_qty)
        )
    ).all()
    return [TierOut(min_qty=r.min_qty, max_qty=r.max_qty, unit_price=r.unit_price) for r in rows]


@router.get("/products/{store_slug}/{product_slug}", response_model=ProductDetail)
async def product_detail(
    store_slug: str, product_slug: str, viewer: DetailViewer, svc: Svc, session: DbSession
) -> ProductDetail:
    row = await public_product_row(session, store_slug, product_slug)
    detail = await build_product_detail(session, svc, viewer, row)
    return detail


async def build_product_detail(session: AsyncSession, svc: Svc, viewer: Viewer, row: Any) -> ProductDetail:
    pid = row.id
    texts = (await session.execute(select(Product.description, Product.packing_text).where(Product.id == pid))).one()
    tiers = await _tiers(session, pid)
    locked = not viewer.is_authenticated
    if locked:
        tiers = tiers[:1]  # guests see the first tier only; this is what the sign-in gate on the page reads
    specs = (
        await session.execute(
            select(ProductSpec.label, ProductSpec.value)
            .where(ProductSpec.product_id == pid)
            .order_by(ProductSpec.sort_order)
        )
    ).all()
    images = (
        (
            await session.execute(
                select(ProductImage.storage_path)
                .where(ProductImage.product_id == pid)
                .order_by(ProductImage.sort_order, ProductImage.created_at)
            )
        )
        .scalars()
        .all()
    )
    certs = (
        await session.execute(
            select(CertificationType.code, CertificationType.name)
            .join(ProductCertification, ProductCertification.certification_type_id == CertificationType.id)
            .where(ProductCertification.product_id == pid)
            .order_by(CertificationType.name)
        )
    ).all()
    valid = set(
        (
            await session.execute(
                select(CertificationType.code)
                .join(StoreCertificate, StoreCertificate.certification_type_id == CertificationType.id)
                .where(
                    StoreCertificate.company_id == row.company_id,
                    StoreCertificate.status == "checked",
                    StoreCertificate.valid_to >= func.current_date(),
                )
            )
        ).scalars()
    )
    docs = (
        await session.execute(
            select(
                ProductDocument.id,
                ProductDocument.kind,
                ProductDocument.valid_to,
                ProductDocument.access,
                ProductDocument.checked_by_staff,
            )
            .where(ProductDocument.product_id == pid)
            .order_by(ProductDocument.created_at)
        )
    ).all()
    faq = (
        await session.execute(
            select(ProductFaq.question, ProductFaq.answer)
            .where(ProductFaq.product_id == pid, ProductFaq.is_public.is_(True))
            .order_by(ProductFaq.created_at)
        )
    ).all()
    rating = (
        await session.execute(
            select(func.round(func.avg(Review.rating_overall), 1), func.count()).where(
                Review.seller_company_id == row.company_id, Review.product_id == pid, Review.status == "visible"
            )
        )
    ).one()
    related_stmt, _ = products_select(ProductFilters(), None, Decimal(1))
    related = (
        await session.execute(
            related_stmt.where(PublicProduct.c.category_id == row.category_id, PublicProduct.c.id != pid)
            .order_by(PublicProduct.c.store_level.desc(), PublicProduct.c.published_at.desc())
            .limit(8)
        )
    ).all()
    return ProductDetail(
        id=pid,
        slug=row.slug,
        title=row.title,
        summary=row.summary,
        description=texts.description,
        category=NamedSlug(slug=row.category_slug, name=row.category_name),
        price=PriceOut(
            currency=row.price_currency,
            min=row.price_min,
            max=row.price_max,
            negotiable=row.price_negotiable,
            on_request=row.price_on_request,
            unit=row.moq_unit,
        ),
        tiers=tiers,
        tiers_locked=locked,
        trade=TradeOut(
            moq=Moq(qty=row.moq_qty, unit=row.moq_unit) if row.moq_qty is not None and row.moq_unit else None,
            incoterms=list(row.incoterms),
            port=row.loading_port,
            hs_code=row.hs_code,
            lead_time_days=lead_days(row.lead_time_min_days, row.lead_time_max_days),
            packing=texts.packing_text,
            origin_country=row.origin_country,
            samples_available=row.samples_available,
            accepts_lc=row.accepts_lc,
        ),
        specs=[SpecOut(label=s.label, value=s.value) for s in specs],
        images=[image_urls(svc.storage, base) for base in images],
        certifications=[CertBadge(code=c.code, name=c.name, verified=c.code in valid) for c in certs],
        documents=[
            DocumentOut(
                id=d.id,
                kind=d.kind,
                valid_to=d.valid_to,
                access=d.access,
                locked=not viewer.can_open(d.access),
                checked_by_staff=d.checked_by_staff,
            )
            for d in docs
        ],
        faq=[FaqOut(question=q.question, answer=q.answer) for q in faq],
        rating=RatingSummary(avg=rating[0], count=rating[1]),
        store=CardStore(slug=row.store_slug, name=row.store_name, country=row.store_country, level=row.store_level),
        related=[product_card(r, svc.storage) for r in related],
    )


@router.get("/products/{store_slug}/{product_slug}/tiers", response_model=list[TierOut])
async def product_tiers(
    store_slug: str, product_slug: str, request: Request, svc: Svc, session: DbSession, viewer: DetailViewer
) -> list[TierOut]:
    if not viewer.is_authenticated:
        raise AppError("AUTH_SESSION_ENDED", "Sign in to continue.", 401)
    row = await public_product_row(session, store_slug, product_slug)
    return await _tiers(session, row.id)

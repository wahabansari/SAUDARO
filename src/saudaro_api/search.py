"""One query builder for the catalog (doc section 4): filters, ranking, keyset paging and facet counts.

Every value reaches the database as a bound parameter; nothing a caller types is pasted into SQL.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    cast,
    exists,
    false,
    func,
    literal,
    or_,
    select,
    tuple_,
)
from sqlalchemy import Numeric as SqlNumeric
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.errors import AppError
from saudaro_api.models import FxRate
from saudaro_api.models_m2 import (
    Category,
    CertificationType,
    ProductCertification,
    PublicProduct,
    PublicStore,
    StoreCertificate,
    StoreStats,
)
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.schemas import Currency
from saudaro_api.textutil import CountryCode

Incoterm = Literal["EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS", "FOB", "CFR", "CIF"]
CertCode = Literal["halal", "haccp", "iso22000", "globalgap", "organic", "brcgs", "ce", "other"]
ProductSort = Literal["relevant", "newest", "price_asc", "price_desc", "moq_asc", "verified"]
StoreSort = Literal["relevant", "newest", "years", "rating"]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,80}$")]
Amount = Annotated[Decimal, Field(ge=0, le=1_000_000_000)]
BIG = Decimal("1000000000000000")
FACET_CAP = 10_000
GUEST_MAX_PAGES = 5
USER_MAX_PAGES = 50
MAX_WORDS = 8


class _Query(BaseModel):
    model_config = ConfigDict(extra="forbid")  # an unknown parameter is a 422 that names the field


class ProductFilters(_Query):
    q: Annotated[str, Field(min_length=2, max_length=80)] | None = None
    category: Slug | None = None
    origin: Annotated[list[CountryCode], Field(max_length=5)] = []
    incoterm: Annotated[list[Incoterm], Field(max_length=11)] = []
    price_min: Amount | None = None
    price_max: Amount | None = None
    currency: Currency | None = None
    moq_min: Amount | None = None
    moq_max: Amount | None = None
    moq_unit: Annotated[str, Field(min_length=1, max_length=20)] | None = Field(default=None, validate_default=True)
    cert: Annotated[list[CertCode], Field(max_length=6)] = []
    verified: bool | None = None
    level: Annotated[int, Field(ge=1, le=3)] | None = None
    samples: bool | None = None
    negotiable: bool | None = None
    lc: bool | None = None
    lead_days_max: Annotated[int, Field(ge=1, le=730)] | None = None
    years_min: Annotated[int, Field(ge=0, le=50)] | None = None
    supplier_type: Literal["manufacturer", "trading", "other"] | None = None
    sort: ProductSort | None = None
    cursor: Annotated[str, Field(max_length=800)] | None = None
    limit: Annotated[int, Field(ge=1, le=48)] = 24
    facets: Annotated[int, Field(ge=0, le=1)] = 0
    group: Slug | None = None  # a subcategory inside one store's page

    @field_validator("price_max")
    @classmethod
    def _price_range(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        low = info.data.get("price_min")
        if value is not None and low is not None and low > value:
            raise ValueError("The lowest price cannot be above the highest price.")
        return value

    @field_validator("moq_max")
    @classmethod
    def _moq_range(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        low = info.data.get("moq_min")
        if value is not None and low is not None and low > value:
            raise ValueError("The smallest quantity cannot be above the largest.")
        return value

    @field_validator("moq_unit")
    @classmethod
    def _unit_with_range(cls, value: str | None, info: ValidationInfo) -> str | None:
        ranged = info.data.get("moq_min") is not None or info.data.get("moq_max") is not None
        if ranged and not value:
            raise ValueError("Choose a unit (kg, ton, piece ...) with a quantity range.")
        return value

    @property
    def effective_sort(self) -> ProductSort:
        return self.sort or ("relevant" if self.q else "newest")

    def fingerprint(self) -> str:
        return query_hash(self.model_dump(exclude={"cursor", "facets"}, mode="json"))


class StoreFilters(_Query):
    q: Annotated[str, Field(min_length=2, max_length=80)] | None = None
    category: Slug | None = None
    country: CountryCode | None = None
    level: Annotated[int, Field(ge=1, le=3)] | None = None
    sort: StoreSort | None = None
    cursor: Annotated[str, Field(max_length=800)] | None = None
    limit: Annotated[int, Field(ge=1, le=48)] = 24

    def fingerprint(self) -> str:
        return query_hash(self.model_dump(exclude={"cursor"}, mode="json"))


def search_words(q: str) -> str:
    return " ".join(q.split()[:MAX_WORDS])


def _usd(price: ColumnElement[Any], currency: ColumnElement[Any], rate: ColumnElement[Any]) -> ColumnElement[Any]:
    return case((currency == "USD", price), else_=price / rate)


# ---------------------------------------------------------------- keyset paging
@dataclass(frozen=True)
class Sort:
    keys: list[ColumnElement[Any]]  # sort expressions; the id column is added last
    kinds: list[str]  # "num" or "dt", to turn a cursor value back into a typed parameter
    id_col: ColumnElement[Any]
    descending: bool

    def order_by(self) -> list[ColumnElement[Any]]:
        cols = [*self.keys, self.id_col]
        return [c.desc() if self.descending else c.asc() for c in cols]

    def after(self, payload: dict[str, Any]) -> ColumnElement[bool]:
        values: list[Any] = []
        for raw, kind in zip(payload["k"], self.kinds, strict=True):
            values.append(datetime.fromisoformat(raw) if kind == "dt" else Decimal(raw))
        values.append(payload["id"])
        left = tuple_(*self.keys, self.id_col)
        right = tuple_(*[literal(v) for v in values[:-1]], cast(literal(values[-1]), self.id_col.type))
        return left < right if self.descending else left > right


def cursor_for(sort: Sort, last: Any, signer: CursorSigner, query: str, page: int) -> str:
    keys: list[str] = []
    for i, kind in enumerate(sort.kinds):
        value = getattr(last, f"k{i}")
        keys.append(value.isoformat() if kind == "dt" else str(value))
    return signer.make({"k": keys, "id": str(last.rid), "p": page + 1}, query=query)


def check_depth(page: int, *, signed_in: bool) -> None:
    if page > (USER_MAX_PAGES if signed_in else GUEST_MAX_PAGES):
        raise AppError("AUTH_RATE_LIMITED", "Sign in to see more results.", 429, extra={"retry_after": 60})


# ---------------------------------------------------------------- products
async def fx_rate_for(session: AsyncSession, currency: str) -> Decimal:
    if currency == "USD":
        return Decimal(1)
    rate = (await session.execute(select(FxRate.rate).where(FxRate.quote == currency))).scalar_one_or_none()
    if rate is None:
        raise AppError(
            "VALIDATION_FAILED",
            "Some fields are invalid.",
            422,
            extra={"field_errors": [{"field": "currency", "message": "Rates for this currency are not available."}]},
        )
    return Decimal(rate)


async def category_ids(session: AsyncSession, slug: str) -> list[str]:
    row = (await session.execute(select(Category.id).where(Category.slug == slug))).scalar_one_or_none()
    if row is None:
        return []
    kids = (await session.execute(select(Category.id).where(Category.parent_id == row))).scalars().all()
    return [row, *kids]


def _cert_ok(p: Any, code: str) -> ColumnElement[bool]:
    """The product lists this certification and the store holds a checked certificate of that type that is still valid."""
    return exists(
        select(1)
        .select_from(ProductCertification)
        .join(CertificationType, CertificationType.id == ProductCertification.certification_type_id)
        .join(
            StoreCertificate,
            and_(
                StoreCertificate.certification_type_id == ProductCertification.certification_type_id,
                StoreCertificate.company_id == p.c.company_id,
                StoreCertificate.status == "checked",
                StoreCertificate.valid_to >= func.current_date(),
            ),
        )
        .where(ProductCertification.product_id == p.c.id, CertificationType.code == code)
    )


def product_conditions(
    f: ProductFilters,
    cats: list[str] | None,
    dst_rate: Decimal,
    src_rate: ColumnElement[Any],
    *,
    skip: frozenset[str] = frozenset(),
) -> list[ColumnElement[bool]]:
    p = PublicProduct
    c: list[ColumnElement[bool]] = []
    if f.q:
        tsq = func.websearch_to_tsquery("simple", func.app.unaccent(search_words(f.q)))
        c.append(p.c.search_vector.op("@@")(tsq))
    if "category" not in skip and f.category:
        c.append(p.c.category_id.in_(cats) if cats else false())
    if f.group:
        c.append(p.c.category_slug == f.group)
    if "origin" not in skip and f.origin:
        c.append(p.c.origin_country.in_(f.origin))
    if "incoterm" not in skip and f.incoterm:
        c.append(p.c.incoterms.overlap(f.incoterm))
    if f.price_min is not None or f.price_max is not None:
        low = _usd(p.c.price_min, p.c.price_currency, src_rate) * dst_rate
        high = _usd(p.c.price_max, p.c.price_currency, src_rate) * dst_rate
        c.append(and_(p.c.price_min.is_not(None), p.c.price_on_request.is_(False)))
        if f.price_min is not None:
            c.append(high >= f.price_min)
        if f.price_max is not None:
            c.append(low <= f.price_max)
    if f.moq_unit and (f.moq_min is not None or f.moq_max is not None):
        c.append(func.lower(p.c.moq_unit) == f.moq_unit.lower())
        if f.moq_min is not None:
            c.append(p.c.moq_qty >= f.moq_min)
        if f.moq_max is not None:
            c.append(p.c.moq_qty <= f.moq_max)
    if "cert" not in skip:
        c.extend(_cert_ok(p, code) for code in f.cert)
    if "level" not in skip:
        if f.verified:
            c.append(p.c.store_level >= 2)
        if f.level:
            c.append(p.c.store_level >= f.level)
    if "samples" not in skip and f.samples:
        c.append(p.c.samples_available.is_(True))
    if "negotiable" not in skip and f.negotiable:
        c.append(p.c.price_negotiable.is_(True))
    if "lc" not in skip and f.lc:
        c.append(p.c.accepts_lc.is_(True))
    if f.lead_days_max:
        c.append(p.c.lead_time_max_days <= f.lead_days_max)
    if f.years_min:
        c.append(p.c.store_since <= func.now() - timedelta(days=365 * f.years_min))
    if f.supplier_type:
        c.append(p.c.supplier_type == f.supplier_type)
    return c


def product_sort(f: ProductFilters, src_rate: ColumnElement[Any], dst_rate: Decimal, tsq: Any) -> Sort:
    p = PublicProduct
    usd = _usd(p.c.price_min, p.c.price_currency, src_rate)
    sort = f.effective_sort
    if sort == "relevant" and tsq is not None:
        recency = 0.1 / (1 + (func.current_date() - cast(p.c.published_at, type_=_DATE)))
        rank = func.round(
            cast(func.ts_rank(p.c.search_vector, tsq) + 0.05 * p.c.store_level + recency, SqlNumeric(12, 6)), 6
        )
        return Sort([rank], ["num"], p.c.id, True)
    if sort == "price_asc":
        return Sort([func.coalesce(func.round(cast(usd, SqlNumeric(18, 4)), 4), BIG)], ["num"], p.c.id, False)
    if sort == "price_desc":
        return Sort([func.coalesce(func.round(cast(usd, SqlNumeric(18, 4)), 4), -1)], ["num"], p.c.id, True)
    if sort == "moq_asc":
        return Sort([func.coalesce(p.c.moq_qty, BIG)], ["num"], p.c.id, False)
    if sort == "verified":
        return Sort([p.c.store_level, p.c.published_at], ["num", "dt"], p.c.id, True)
    return Sort([p.c.published_at], ["dt"], p.c.id, True)


from sqlalchemy import Date as _DATE  # noqa: E402


def products_select(f: ProductFilters, cats: list[str] | None, dst_rate: Decimal) -> tuple[Select[Any], Sort]:
    """The page query: card columns plus the sort keys (k0, k1) and the id (rid) the cursor needs."""
    p = PublicProduct
    src = FxRate
    src_rate = func.coalesce(src.rate, 1)
    tsq = func.websearch_to_tsquery("simple", func.app.unaccent(search_words(f.q))) if f.q else None
    sort = product_sort(f, src_rate, dst_rate, tsq)
    keys = [k.label(f"k{i}") for i, k in enumerate(sort.keys)]
    stmt = (
        select(*p.c, sort.id_col.label("rid"), *keys)
        .select_from(p.outerjoin(src, src.quote == p.c.price_currency))
        .where(*product_conditions(f, cats, dst_rate, src_rate))
    )
    return stmt, sort


async def facet_counts(
    session: AsyncSession, f: ProductFilters, cats: list[str] | None, dst_rate: Decimal
) -> dict[str, Any]:
    """Counts per option with the other filters applied, each capped at 10,000 so no count runs long."""
    p = PublicProduct
    src_rate = func.coalesce(FxRate.rate, 1)
    base = p.outerjoin(FxRate, FxRate.quote == p.c.price_currency)

    def capped(*cols: ColumnElement[Any], skip: frozenset[str]) -> Any:
        return (
            select(*cols)
            .select_from(base)
            .where(*product_conditions(f, cats, dst_rate, src_rate, skip=skip))
            .limit(FACET_CAP)
            .subquery()
        )

    out: dict[str, Any] = {}
    sub = capped(p.c.category_slug.label("slug"), p.c.category_name.label("name"), skip=frozenset({"category"}))
    rows = await session.execute(select(sub.c.slug, sub.c.name, func.count()).group_by(sub.c.slug, sub.c.name))
    out["category"] = sorted(
        ({"slug": r[0], "name": r[1], "count": r[2]} for r in rows), key=lambda d: (-d["count"], d["slug"])
    )
    sub = capped(p.c.origin_country.label("v"), skip=frozenset({"origin"}))
    rows = await session.execute(select(sub.c.v, func.count()).where(sub.c.v.is_not(None)).group_by(sub.c.v))
    out["origin"] = sorted(({"value": r[0], "count": r[1]} for r in rows), key=lambda d: (-d["count"], d["value"]))
    sub = capped(func.unnest(p.c.incoterms).label("v"), skip=frozenset({"incoterm"}))
    rows = await session.execute(select(sub.c.v, func.count()).group_by(sub.c.v))
    out["incoterm"] = sorted(({"value": r[0], "count": r[1]} for r in rows), key=lambda d: (-d["count"], d["value"]))
    sub = capped(p.c.store_level.label("v"), skip=frozenset({"level"}))
    rows = await session.execute(select(sub.c.v, func.count()).group_by(sub.c.v))
    out["level"] = sorted(({"value": r[0], "count": r[1]} for r in rows), key=lambda d: d["value"])
    flags = {
        "samples": p.c.samples_available,
        "negotiable": p.c.price_negotiable,
        "lc": p.c.accepts_lc,
    }
    for name, column in flags.items():
        sub = capped(column.label("v"), skip=frozenset({name}))
        out[name] = (await session.execute(select(func.count()).select_from(sub).where(sub.c.v.is_(True)))).scalar_one()
    sub = capped(p.c.id, p.c.company_id, skip=frozenset({"cert"}))
    certs: list[dict[str, Any]] = []
    for code in ("halal", "haccp", "iso22000", "globalgap", "organic", "brcgs", "ce"):
        n = (
            await session.execute(select(func.count()).select_from(sub).where(_cert_ok(_AliasProduct(sub), code)))
        ).scalar_one()
        if n:
            certs.append({"value": code, "count": n})
    out["cert"] = certs
    return out


class _AliasProduct:
    """Lets _cert_ok read id and company_id from a subquery as if it were the view."""

    def __init__(self, sub: Any) -> None:
        self.c = sub.c


# ---------------------------------------------------------------- stores
def store_select(f: StoreFilters, cats: list[str] | None) -> tuple[Select[Any], Sort]:
    s = PublicStore
    stats = StoreStats
    similarity = func.app.similarity(s.c.display_name, f.q) if f.q else None
    sort_name = f.sort or ("relevant")
    if sort_name == "relevant":
        key = func.round(cast(similarity, SqlNumeric(8, 4)) + s.c.level, 4) if similarity is not None else s.c.level
        sort = Sort([key], ["num"], s.c.company_id, True)
    elif sort_name == "newest":
        sort = Sort([s.c.published_at], ["dt"], s.c.company_id, True)
    elif sort_name == "years":
        sort = Sort([s.c.member_since], ["dt"], s.c.company_id, False)
    else:
        sort = Sort([func.coalesce(stats.rating_avg, -1)], ["num"], s.c.company_id, True)
    keys = [k.label(f"k{i}") for i, k in enumerate(sort.keys)]
    stmt = select(*s.c, stats.on_time_rate, stats.response_rate, sort.id_col.label("rid"), *keys).select_from(
        s.outerjoin(stats, stats.company_id == s.c.company_id)
    )
    if f.q:
        needle = f.q.lower()
        stmt = stmt.where(
            or_(
                func.strpos(func.lower(s.c.display_name), needle) > 0,
                func.strpos(func.lower(func.coalesce(s.c.main_products, "")), needle) > 0,
                func.app.word_similarity(f.q, s.c.display_name) > 0.4,
            )
        )
    if f.country:
        stmt = stmt.where(s.c.country == f.country)
    if f.level:
        stmt = stmt.where(s.c.level >= f.level)
    if f.category:
        sells = exists(
            select(1)
            .select_from(PublicProduct)
            .where(
                PublicProduct.c.company_id == s.c.company_id,
                PublicProduct.c.category_id.in_(cats) if cats else false(),
            )
        )
        stmt = stmt.where(sells)
    return stmt, sort

"""Module 2 request and response shapes. Public responses list their fields on purpose (guests see nothing else)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationInfo, field_validator

from saudaro_api.schemas import Currency, Strict
from saudaro_api.search import CertCode, Incoterm
from saudaro_api.textutil import CountryCode, text_field

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Qty = Annotated[int, Field(ge=1, le=9_999_999_999)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]{2,60}$")]
ProductStatus = Literal["draft", "published", "hidden", "removed"]
DocKind = Literal["invoice_sample", "packing_list", "certificate", "origin", "lab_report"]
DocAccess = Literal["public", "verified_importers"]
Band = Literal["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+"]
BusinessType = Literal["manufacturer", "trading", "other"]


# ------------------------------------------------------------------ public output
class Out(Strict):
    pass


class ImageUrls(Out):
    large: str
    medium: str
    thumb: str


class CardStore(Out):
    slug: str
    name: str
    country: str
    level: int


class NamedSlug(Out):
    slug: str
    name: str


class Moq(Out):
    qty: Decimal
    unit: str


class PriceOut(Out):
    currency: str
    min: Decimal | None
    max: Decimal | None
    negotiable: bool
    on_request: bool
    unit: str | None = None


class ProductCard(Out):
    id: str
    slug: str
    title: str
    image: ImageUrls | None
    category: NamedSlug
    store: CardStore
    moq: Moq | None
    lead_time_days: list[int] | None
    incoterm: str | None
    loading_port: str | None
    price: PriceOut


class ProductPage(Out):
    items: list[ProductCard]
    facets: dict[str, Any] | None = None
    next_cursor: str | None = None
    sign_in_for_more: bool = False


class StoreCard(Out):
    slug: str
    name: str
    city: str | None
    country: str
    main_products: str | None
    level: int
    years_on_saudaro: int
    response_rate: Decimal | None
    on_time_rate: Decimal | None
    logo: str | None


class StorePage(Out):
    items: list[StoreCard]
    next_cursor: str | None = None
    sign_in_for_more: bool = False


class TierOut(Out):
    min_qty: int
    max_qty: int | None
    unit_price: Decimal


class SpecOut(Out):
    label: str
    value: str


class DocumentOut(Out):
    id: str
    kind: str
    valid_to: date | None
    access: str
    locked: bool
    checked_by_staff: bool


class CertBadge(Out):
    code: str
    name: str
    verified: bool


class FaqOut(Out):
    question: str
    answer: str


class RatingSummary(Out):
    avg: Decimal | None
    count: int


class TradeOut(Out):
    moq: Moq | None
    incoterms: list[str]
    port: str | None
    hs_code: str | None
    lead_time_days: list[int] | None
    packing: str | None
    origin_country: str | None
    samples_available: bool
    accepts_lc: bool


class ProductDetail(Out):
    id: str
    slug: str
    title: str
    summary: str | None
    description: str | None
    category: NamedSlug
    price: PriceOut
    tiers: list[TierOut]
    tiers_locked: bool
    trade: TradeOut
    specs: list[SpecOut]
    images: list[ImageUrls]
    certifications: list[CertBadge]
    documents: list[DocumentOut]
    faq: list[FaqOut]
    rating: RatingSummary
    store: CardStore
    related: list[ProductCard]


class StoreCertOut(Out):
    code: str
    name: str
    valid_to: date
    checked: bool


class StoreStatsOut(Out):
    deals_completed: int | None = None
    on_time_rate: Decimal | None = None
    response_rate: Decimal | None = None
    dispute_rate: Decimal | None = None
    repeat_buyer_rate: Decimal | None = None
    avg_reply_hours: Decimal | None = None
    rating_avg: Decimal | None = None
    rating_count: int | None = None
    export_markets_count: int | None = None


class StoreDetail(Out):
    slug: str
    name: str
    city: str | None
    country: str
    about: str | None
    main_products: str | None
    logo: str | None
    cover: str | None
    level: int
    verified_until: date | None
    supplier_type: str | None
    years_on_saudaro: int
    year_established: int | None
    employees_band: str | None
    export_markets: list[str]
    certificates: list[StoreCertOut]
    stats: StoreStatsOut
    product_count: int
    review_count: int


class ReviewOut(Out):
    author: str | None
    country: str | None
    month: str
    rating: int
    text: str | None
    title: str | None = None
    would_order_again: str | None = None
    reply: str | None = None
    reply_month: str | None = None


class ReviewPage(Out):
    breakdown: dict[str, int]
    average: Decimal | None
    count: int
    items: list[ReviewOut]
    next_cursor: str | None = None


class CategoryOut(Out):
    slug: str
    name: str
    product_count: int
    children: list["CategoryOut"] = []  # noqa: RUF012


class MarketSummary(Out):
    products: int
    price_usd: list[Decimal | None]
    moq: dict[str, Any] | None
    ports: list[str]
    lead_time_days: list[int | None]
    verified_exporters: int


class CategoryDetail(Out):
    slug: str
    name: str
    parent: NamedSlug | None
    children: list[CategoryOut]
    market_summary: MarketSummary | None


class HomeOut(Out):
    featured: list[ProductCard]
    categories: list[CategoryOut]
    totals: dict[str, Any]


# ------------------------------------------------------------------ seller input
class TierIn(Strict):
    min_qty: Qty
    max_qty: Qty | None = None
    unit_price: Money


class SpecIn(Strict):
    label: text_field(1, 60)  # type: ignore[valid-type]
    value: text_field(1, 200)  # type: ignore[valid-type]


class ProductPatchIn(Strict):
    title: text_field(5, 140) | None = None  # type: ignore[valid-type]
    category_slug: Annotated[str, Field(pattern=r"^[a-z0-9-]{2,80}$")] | None = None
    summary: text_field(0, 300) | None = None  # type: ignore[valid-type]
    description: text_field(0, 5000) | None = None  # type: ignore[valid-type]
    moq_qty: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)] | None = None
    moq_unit: text_field(1, 20) | None = None  # type: ignore[valid-type]
    incoterms: Annotated[list[Incoterm], Field(max_length=11)] | None = None
    loading_port: text_field(0, 100) | None = None  # type: ignore[valid-type]
    hs_code: Annotated[str, Field(pattern=r"^[0-9.]{4,12}$")] | None = None
    lead_time_min_days: Annotated[int, Field(ge=0, le=730)] | None = None
    lead_time_max_days: Annotated[int, Field(ge=0, le=730)] | None = None
    packing_text: text_field(0, 300) | None = None  # type: ignore[valid-type]
    price_currency: Currency | None = None
    price_min: Money | None = None
    price_max: Money | None = None
    price_negotiable: bool | None = None
    price_on_request: bool | None = None
    samples_available: bool | None = None
    accepts_lc: bool | None = None
    origin_country: CountryCode | None = None
    certification_codes: Annotated[list[CertCode], Field(max_length=8)] | None = None

    @field_validator("price_max")
    @classmethod
    def _price_range(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        low = info.data.get("price_min")
        if value is not None and low is not None and low > value:
            raise ValueError("The lowest price cannot be above the highest price.")
        return value

    @field_validator("lead_time_max_days")
    @classmethod
    def _lead_range(cls, value: int | None, info: ValidationInfo) -> int | None:
        low = info.data.get("lead_time_min_days")
        if value is not None and low is not None and low > value:
            raise ValueError("The shortest lead time cannot be above the longest.")
        return value


class ProductCreateIn(ProductPatchIn):
    title: text_field(5, 140)  # type: ignore[valid-type]
    tiers: list[TierIn] | None = Field(default=None, max_length=50)
    specs: Annotated[list[SpecIn], Field(max_length=30)] | None = None


class TiersIn(Strict):
    tiers: list[TierIn] = Field(max_length=50)


class SpecsIn(Strict):
    specs: Annotated[list[SpecIn], Field(max_length=30)]


class StoreCreateIn(Strict):
    display_name: text_field(2, 80)  # type: ignore[valid-type]
    slug: Slug | None = None
    country: CountryCode
    city: text_field(1, 100)  # type: ignore[valid-type]
    about: text_field(0, 3000) | None = None  # type: ignore[valid-type]
    main_products: text_field(0, 300) | None = None  # type: ignore[valid-type]
    business_type: BusinessType | None = None


class StorePatchIn(Strict):
    display_name: text_field(2, 80) | None = None  # type: ignore[valid-type]
    country: CountryCode | None = None
    city: text_field(1, 100) | None = None  # type: ignore[valid-type]
    about: text_field(0, 3000) | None = None  # type: ignore[valid-type]
    main_products: text_field(0, 300) | None = None  # type: ignore[valid-type]
    export_markets: Annotated[list[CountryCode], Field(max_length=40)] | None = None
    year_established: Annotated[int, Field(ge=1800, le=2100)] | None = None
    employees_band: Band | None = None
    business_type: BusinessType | None = None


class OrderIn(Strict):
    ids: Annotated[list[str], Field(min_length=1, max_length=8)]


class CertificateOut(Out):
    id: str
    type: str
    number: str
    issuer: str
    valid_from: date
    valid_to: date
    status: str
    created_at: datetime


class SelfImageOut(Out):
    id: str
    urls: ImageUrls
    width: int
    height: int
    sort_order: int
    alt_text: str | None


class SelfDocumentOut(Out):
    id: str
    kind: str
    access: str
    valid_to: date | None
    original_name: str | None
    checked_by_staff: bool
    status: str


# ------------------------------------------------------------------ engagement
class CompareIn(Strict):
    store_ids: list[str] = Field(max_length=20)  # the handler answers COMPARE_LIMIT above 4


class ReportIn(Strict):
    target_type: Literal["product", "store", "review", "thread", "message"]
    target_id: Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{36}$")]
    reason: Literal["spam", "fake", "offensive", "wrong_info", "ip_violation", "other"]
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class DecisionIn(Strict):
    decision: Literal["accept", "reject"]
    reason_code: (
        Literal["expired", "name_mismatch", "unreadable", "bank_letter_other_company", "wrong_type", "other"] | None
    ) = None
    note: text_field(0, 1000) | None = None  # type: ignore[valid-type]


class ApplicationDecisionIn(Strict):
    decision: Literal["approve", "needs_changes", "reject"]
    note: text_field(1, 1000)  # type: ignore[valid-type]
    high_risk: bool = False


class ReasonIn(Strict):
    reason: text_field(3, 500)  # type: ignore[valid-type]


class ResolveIn(Strict):
    action: Literal["actioned", "dismissed"]
    note: text_field(1, 1000)  # type: ignore[valid-type]


class CertDecisionIn(Strict):
    decision: Literal["accept", "reject"]
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class ApplicationCreateIn(Strict):
    target_level: Literal[2, 3]


# ------------------------------------------------------------------ seller output
class SelfProductOut(Out):
    id: str
    slug: str
    title: str
    status: str
    category_slug: str | None
    summary: str | None
    description: str | None
    moq: Moq | None
    incoterms: list[str]
    loading_port: str | None
    hs_code: str | None
    lead_time_days: list[int] | None
    packing: str | None
    price: PriceOut
    samples_available: bool
    accepts_lc: bool
    origin_country: str | None
    certification_codes: list[str]
    tiers: list[TierOut]
    specs: list[SpecOut]
    images: list[SelfImageOut]
    documents: list[SelfDocumentOut]
    published_at: datetime | None
    view_count: int
    updated_at: datetime


class SelfProductRow(Out):
    id: str
    slug: str
    title: str
    status: str
    image: ImageUrls | None
    updated_at: datetime
    view_count: int


class SelfProductPage(Out):
    items: list[SelfProductRow]
    next_cursor: str | None = None


class SelfStoreOut(Out):
    exists: bool
    slug: str | None = None
    display_name: str | None = None
    status: str | None = None
    country: str | None = None
    city: str | None = None
    about: str | None = None
    main_products: str | None = None
    export_markets: list[str] = []  # noqa: RUF012
    year_established: int | None = None
    employees_band: str | None = None
    logo: str | None = None
    cover: str | None = None
    level: int = 0
    product_limit: int = 0
    missing_to_publish: list[str] = []  # noqa: RUF012
    published_at: datetime | None = None

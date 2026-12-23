"""Module 3 request and response shapes for RFQs and quotations."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator

from saudaro_api.schemas import Currency, Strict
from saudaro_api.search import CertCode, Incoterm
from saudaro_api.textutil import CountryCode, text_field

Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=3)]
Visibility = Literal["verified", "invited", "private_link"]
SamplePref = Literal["none", "free", "paid_ok"]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,80}$")]
RfqListStatus = Literal["all", "open", "quotes_received", "draft", "closed"]
QuoteSort = Literal["price", "lead_time", "rating", "newest"]
SamplePolicy = Literal["free", "paid", "none"]
BoardNumber = Annotated[str, Field(pattern=r"^RFQ-\d{4}-\d{5}$")]


class RfqFields(Strict):
    """Every field optional: a draft may be incomplete. Publish checks the required ones."""

    product_name: text_field(3, 140) | None = None  # type: ignore[valid-type]
    category: Slug | None = None
    hs_code: Annotated[str, Field(pattern=r"^[0-9.]{4,12}$")] | None = None
    specs: text_field(0, 3000) | None = None  # type: ignore[valid-type]
    quantity: Quantity | None = None
    unit: text_field(1, 20) | None = None  # type: ignore[valid-type]
    target_price: Amount | None = None
    target_currency: Currency | None = None
    target_visible: bool | None = None
    quotes_due_at: datetime | None = None
    delivery_by: date | None = None
    sample_pref: SamplePref | None = None
    incoterm: Incoterm | None = None
    payment_terms: text_field(0, 200) | None = None  # type: ignore[valid-type]
    dest_country: CountryCode | None = None
    dest_port: text_field(0, 100) | None = None  # type: ignore[valid-type]
    packaging: Annotated[list[text_field(1, 60)], Field(max_length=10)] | None = None  # type: ignore[valid-type]
    visibility: Visibility | None = None
    required_certs: Annotated[list[CertCode], Field(max_length=6)] | None = None
    supplier_country: CountryCode | None = None
    min_supplier_years: Annotated[int, Field(ge=0, le=50)] | None = None
    billing_name: text_field(0, 140) | None = None  # type: ignore[valid-type]
    tax_no: text_field(2, 64) | None = None  # type: ignore[valid-type]
    billing_address: text_field(0, 400) | None = None  # type: ignore[valid-type]
    invoice_currency: Currency | None = None
    invoice_prefs: dict[str, bool] | None = None

    @field_validator("quotes_due_at")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Add a time zone to the date.")
        return value

    @field_validator("invoice_prefs")
    @classmethod
    def _prefs(cls, value: dict[str, bool] | None) -> dict[str, bool] | None:
        if value is not None and (len(value) > 10 or any(len(k) > 40 for k in value)):
            raise ValueError("Too many options.")
        return value


class MatchPreviewIn(Strict):
    category: Slug | None = None
    visibility: Visibility = "verified"
    required_certs: Annotated[list[CertCode], Field(max_length=6)] = Field(default_factory=list)
    supplier_country: CountryCode | None = None
    min_supplier_years: Annotated[int, Field(ge=0, le=50)] | None = None
    invited_count: Annotated[int, Field(ge=0, le=50)] = 0


class InviteIn(Strict):
    store_slugs: Annotated[list[Slug], Field(min_length=1, max_length=50)]


class ExtendIn(Strict):
    quotes_due_at: datetime

    @field_validator("quotes_due_at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Add a time zone to the date.")
        return value


class AnswerIn(Strict):
    answer: text_field(1, 1000)  # type: ignore[valid-type]
    is_public: bool = False


class QuestionIn(Strict):
    question: text_field(3, 500)  # type: ignore[valid-type]


class QuoteIn(Strict):
    price: Amount
    currency: Currency
    qty_available: Quantity
    unit: text_field(1, 20)  # type: ignore[valid-type]
    incoterm: Incoterm
    port: text_field(0, 100) | None = None  # type: ignore[valid-type]
    payment_terms: text_field(0, 200) | None = None  # type: ignore[valid-type]
    lead_time_days: Annotated[int, Field(ge=0, le=730)] | None = None
    moq: Quantity | None = None
    sample_policy: SamplePolicy = "none"
    valid_until: datetime
    note: text_field(0, 1000) | None = None  # type: ignore[valid-type]
    product_slug: Slug | None = None
    confirm: bool = False

    @field_validator("valid_until")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Add a time zone to the date.")
        return value


class QuotePatch(Strict):
    price: Amount | None = None
    currency: Currency | None = None
    qty_available: Quantity | None = None
    payment_terms: text_field(0, 200) | None = None  # type: ignore[valid-type]
    lead_time_days: Annotated[int, Field(ge=0, le=730)] | None = None
    valid_until: datetime | None = None
    note: text_field(0, 1000) | None = None  # type: ignore[valid-type]
    confirm: bool = False


# ------------------------------------------------------------------ output
class Out(Strict):
    pass


class AttachmentOut(Out):
    id: str
    name: str | None
    mime: str
    size_bytes: int


class EventOut(Out):
    kind: str
    detail: dict[str, Any]
    created_at: datetime


class NamedOut(Out):
    slug: str
    name: str


class RfqOut(Out):
    id: str
    number: str | None
    status: str
    product_name: str | None
    category: NamedOut | None
    hs_code: str | None
    specs: str | None
    quantity: Decimal | None
    unit: str | None
    target_price: Decimal | None
    target_currency: str | None
    target_visible: bool
    quotes_due_at: datetime | None
    delivery_by: date | None
    sample_pref: str
    incoterm: str | None
    payment_terms: str | None
    dest_country: str | None
    dest_port: str | None
    packaging: list[str]
    visibility: str
    required_certs: list[str]
    supplier_country: str | None
    min_supplier_years: int | None
    billing_name: str | None
    tax_no_set: bool
    billing_address: str | None
    invoice_currency: str | None
    invoice_prefs: dict[str, Any]
    published_at: datetime | None
    closed_at: datetime | None
    quote_count: int
    attachments: list[AttachmentOut]
    events: list[EventOut]
    private_link: str | None = None  # shown once, at publish
    created_at: datetime


class RfqRow(Out):
    id: str
    number: str | None
    status: str
    product_name: str | None
    quantity: Decimal | None
    unit: str | None
    quotes_due_at: datetime | None
    quote_count: int
    awaiting_reply: int = 0
    created_at: datetime


class RfqCounts(Out):
    open: int
    quotes_received: int
    awaiting_reply: int
    draft: int
    closed: int


class RfqPage(Out):
    items: list[RfqRow]
    counts: RfqCounts
    next_cursor: str | None = None


class MatchCount(Out):
    count: int


class BoardItem(Out):
    number: str
    product_name: str
    category: NamedOut | None
    quantity: Decimal | None
    unit: str | None
    dest_country: str | None
    dest_port: str | None
    incoterm: str | None
    quote_count: int
    quotes_due_at: datetime | None
    target_price: Decimal | None = None
    target_currency: str | None = None


class BoardTotals(Out):
    open_now: int
    countries_asking: int
    median_hours_to_first_quote: float | None


class BoardPage(Out):
    items: list[BoardItem]
    totals: BoardTotals
    next_cursor: str | None = None


class BoardDetail(Out):
    """Guests get the public fields; a store that was matched or invited gets the rest; buyer details come after it quotes."""

    number: str
    status: str
    product_name: str
    category: NamedOut | None
    quantity: Decimal | None
    unit: str | None
    dest_country: str | None
    dest_port: str | None
    incoterm: str | None
    quote_count: int
    quotes_due_at: datetime | None
    target_price: Decimal | None = None
    target_currency: str | None = None
    full: bool = False
    id: str | None = None
    specs: str | None = None
    hs_code: str | None = None
    delivery_by: date | None = None
    sample_pref: str | None = None
    payment_terms: str | None = None
    packaging: list[str] | None = None
    buyer_name: str | None = None
    attachments: list[AttachmentOut] | None = None
    my_quote_id: str | None = None
    my_thread_id: str | None = None


class ForMeItem(Out):
    id: str
    number: str
    product_name: str
    quantity: Decimal | None
    unit: str | None
    dest_country: str | None
    quotes_due_at: datetime | None
    quoted: bool


class ForMePage(Out):
    items: list[ForMeItem]
    next_cursor: str | None = None


class StoreMini(Out):
    slug: str
    name: str
    city: str | None
    country: str
    level: int
    rating_avg: Decimal | None
    response_rate: Decimal | None
    on_time_rate: Decimal | None


class QuoteOut(Out):
    id: str
    rfq_id: str
    status: str
    version: int
    price: Decimal
    currency: str
    qty_available: Decimal
    unit: str
    incoterm: str
    port: str | None
    payment_terms: str | None
    lead_time_days: int | None
    moq: Decimal | None
    sample_policy: str
    valid_until: datetime
    note: str | None
    has_file: bool
    created_at: datetime
    updated_at: datetime
    thread_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    store: StoreMini | None = None


class QuoteList(Out):
    items: list[QuoteOut]


class CompareRow(Out):
    quote: QuoteOut
    certificates: list[str]


class CompareOut(Out):
    items: list[CompareRow]


class QuestionOut(Out):
    id: str
    question: str
    answer: str | None
    is_public: bool
    store_name: str | None = None
    created_at: datetime
    answered_at: datetime | None


class QuestionList(Out):
    items: list[QuestionOut]


class LinkOut(Out):
    url: str
    expires_in: int

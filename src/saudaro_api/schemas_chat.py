"""Module 3 request and response shapes: threads, messages, offers, deals, samples, notifications."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from saudaro_api.schemas import Currency, Strict
from saudaro_api.schemas_m3 import Amount, Out, Quantity, Slug
from saudaro_api.search import Incoterm
from saudaro_api.textutil import CountryCode, text_field

OfferStatus = Literal["pending", "accepted", "countered", "expired", "withdrawn"]
ThreadTab = Literal["all", "unread", "offers", "orders"]
SampleStatus = Literal["draft", "requested", "accepted", "declined", "shipped", "delivered", "cancelled"]
CourierMode = Literal["store_arranges_buyer_pays", "buyer_arranges", "store_pays"]


# ------------------------------------------------------------------ requests
class ThreadIn(Strict):
    """Open a thread about a product, or with a store that quoted on the caller's RFQ."""

    product_id: UUID | None = None
    store_slug: Slug | None = None
    rfq_id: UUID | None = None

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        by_product = self.product_id is not None and self.store_slug is None and self.rfq_id is None
        by_rfq = self.product_id is None and self.store_slug is not None and self.rfq_id is not None
        if not (by_product or by_rfq):
            raise ValueError("Send a product, or a store with an RFQ.")
        return self


class MessageIn(Strict):
    client_id: UUID
    body: text_field(1, 2000)  # type: ignore[valid-type]


class ReadIn(Strict):
    last_message_id: Annotated[int, Field(ge=1, le=2**62)]


class OfferIn(Strict):
    price: Amount
    currency: Currency
    qty: Quantity
    unit: text_field(1, 20)  # type: ignore[valid-type]
    incoterm: Incoterm
    port: text_field(0, 100) | None = None  # type: ignore[valid-type]
    payment_terms: text_field(0, 200) | None = None  # type: ignore[valid-type]
    lead_time_days: Annotated[int, Field(ge=0, le=730)] | None = None
    valid_hours: Annotated[int, Field(ge=1, le=336)] = 48
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class AcceptIn(Strict):
    offer_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RequestDetailsIn(Strict):
    quote_ids: Annotated[list[UUID], Field(min_length=1, max_length=20)]
    message: text_field(1, 1000)  # type: ignore[valid-type]


class DeliveryIn(Strict):
    company: text_field(1, 140)  # type: ignore[valid-type]
    contact: text_field(1, 100)  # type: ignore[valid-type]
    phone: Annotated[str, Field(pattern=r"^\+?[0-9 ()-]{7,24}$")]
    address: text_field(5, 300)  # type: ignore[valid-type]
    city: text_field(1, 100)  # type: ignore[valid-type]
    country: CountryCode


class SampleIn(Strict):
    product_id: UUID
    type: Literal["free", "paid"]
    qty: Quantity
    unit: text_field(1, 20)  # type: ignore[valid-type]
    test_purpose: text_field(0, 500) | None = None  # type: ignore[valid-type]
    courier_mode: CourierMode
    delivery: DeliveryIn
    fee_amount: Amount | None = None
    fee_currency: Currency | None = None
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class SampleReasonIn(Strict):
    reason: text_field(0, 300) | None = None  # type: ignore[valid-type]


class ShipIn(Strict):
    courier: text_field(1, 80)  # type: ignore[valid-type]
    tracking_no: text_field(1, 80)  # type: ignore[valid-type]


class NotificationsReadIn(Strict):
    ids: Annotated[list[UUID], Field(max_length=100)] | None = None
    all: bool = False

    @model_validator(mode="after")
    def _either(self) -> Self:
        if self.all == bool(self.ids):
            raise ValueError("Send ids, or all: true.")
        return self


# ------------------------------------------------------------------ responses
class CompanyMini(Out):
    id: str
    name: str
    slug: str | None = None
    city: str | None = None
    country: str | None = None
    level: int = 0


class OfferOut(Out):
    id: str
    thread_id: str
    from_me: bool
    status: OfferStatus
    price: Decimal
    currency: str
    qty: Decimal
    unit: str
    incoterm: str
    port: str | None
    payment_terms: str | None
    lead_time_days: int | None
    valid_until: datetime
    note: str | None
    total: Decimal
    parent_offer_id: str | None
    created_at: datetime
    offer_hash: str


class FileOut(Out):
    id: str
    name: str | None
    mime: str
    size_bytes: int


class SampleBrief(Out):
    id: str
    status: SampleStatus
    type: str
    qty: Decimal
    unit: str
    product_title: str | None


class MessageOut(Out):
    id: int
    ref: str
    type: Literal["text", "offer", "file", "system", "sample"]
    body: str | None
    masked: bool
    removed: bool
    from_me: bool | None  # None for a server line
    sender_user_id: str | None = None
    created_at: datetime
    offer: OfferOut | None = None
    file: FileOut | None = None
    sample: SampleBrief | None = None
    client_id: str | None = None
    masked_warning: bool = False


class MessagePage(Out):
    items: list[MessageOut]
    has_more: bool
    other_last_read_id: int


class LastMessage(Out):
    preview: str | None
    type: str
    at: datetime
    from_me: bool | None


class PendingOffer(Out):
    id: str
    from_me: bool
    price: Decimal
    currency: str
    qty: Decimal
    unit: str
    valid_until: datetime


class ThreadOut(Out):
    id: str
    kind: str
    status: str
    rfq_id: str | None
    rfq_number: str | None
    subject: str | None
    other: CompanyMini
    i_am: Literal["buyer", "seller"]
    last_message: LastMessage | None
    unread: int
    muted: bool
    pending_offer: PendingOffer | None
    deal_id: str | None
    blocked_by_me: bool = False
    blocked_me: bool = False


class ThreadPage(Out):
    items: list[ThreadOut]
    next_cursor: str | None = None
    counts: dict[str, int]


class DealOut(Out):
    id: str
    thread_id: str
    rfq_id: str | None
    product_title: str | None
    qty: Decimal
    unit: str
    price: Decimal
    currency: str
    incoterm: str
    port: str | None
    payment_terms: str | None
    lead_time_days: int | None
    total: Decimal
    agreed_at: datetime
    status: str
    buyer: CompanyMini
    seller: CompanyMini


class ThreadDetail(ThreadOut):
    other_online: bool
    other_last_read_id: int
    deal: DealOut | None
    price_history: list[OfferOut]
    files: list[FileOut]
    rfq_product: str | None = None
    rfq_quantity: Decimal | None = None
    rfq_unit: str | None = None


class NegotiationRow(Out):
    thread_id: str
    other: CompanyMini
    subject: str | None
    rfq_number: str | None
    status: str
    awaiting_you: bool
    last_price: Decimal | None
    currency: str | None
    qty: Decimal | None
    unit: str | None
    valid_until: datetime | None
    updated_at: datetime | None


class BestOffer(Out):
    subject: str
    price: Decimal
    currency: str
    unit: str
    other_name: str
    thread_id: str


class Negotiations(Out):
    active: int
    awaiting_you: int
    deals: int
    best: list[BestOffer]
    items: list[NegotiationRow]


class SampleDeliveryOut(Out):
    company: str | None
    contact: str | None
    phone: str | None
    address: str | None
    city: str | None
    country: str | None


class SampleOut(Out):
    id: str
    thread_id: str
    product_id: str | None
    product_title: str | None
    other: CompanyMini
    i_am: Literal["buyer", "seller"]
    type: str
    qty: Decimal
    unit: str
    test_purpose: str | None
    courier_mode: str
    fee_amount: Decimal | None
    fee_currency: str | None
    note: str | None
    status: SampleStatus
    decline_reason: str | None
    courier: str | None
    tracking_no: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    delivery: SampleDeliveryOut | None = None


class SamplePage(Out):
    items: list[SampleOut]
    next_cursor: str | None = None


class NotificationOut(Out):
    id: str
    kind: str
    title: str
    body_short: str | None
    link: str | None
    read: bool
    created_at: datetime


class NotificationPage(Out):
    items: list[NotificationOut]
    unread: int
    next_cursor: str | None = None


class UnreadOut(Out):
    notifications: int
    threads: int
    rfqs_awaiting: int

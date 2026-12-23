"""Module 5 request shapes. Every model refuses unknown fields. Amounts travel as strings (money.parse_amount)."""

from datetime import date
from typing import Literal

from pydantic import Field

from saudaro_api.schemas import Email, Strict
from saudaro_api.textutil import text_field

DocType = Literal["proforma", "commercial", "credit_note"]
Template = Literal["classic", "modern", "minimal"]
AssetKind = Literal["logo", "signature", "stamp"]
ShareSource = Literal["wa", "li", "em", "fb", "qr", "w"]
HexColor = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class ItemIn(Strict):
    description: text_field(2, 300)  # type: ignore[valid-type]
    hs_code: str | None = Field(default=None, pattern=r"^\d{6,10}$")
    quantity: str
    unit: text_field(1, 20)  # type: ignore[valid-type]
    unit_price: str


class InvoiceFields(Strict):
    issue_date: date | None = None
    valid_until: date | None = None
    due_date: date | None = None
    incoterm: str | None = None
    incoterm_place: text_field(0, 120) | None = None  # type: ignore[valid-type]
    payment_terms_code: text_field(0, 40) | None = None  # type: ignore[valid-type]
    port_of_loading: text_field(0, 120) | None = None  # type: ignore[valid-type]
    lead_time_days: int | None = Field(default=None, ge=1, le=365)
    bill_to_name: text_field(2, 200) | None = None  # type: ignore[valid-type]
    bill_to_address: text_field(2, 500) | None = None  # type: ignore[valid-type]
    bill_to_tax_no: text_field(0, 64) | None = None  # type: ignore[valid-type]
    freight: str | None = None
    insurance: str | None = None
    discount: str | None = None
    terms_text: text_field(0, 1200) | None = None  # type: ignore[valid-type]
    message_text: text_field(0, 1000) | None = None  # type: ignore[valid-type]
    template: Template | None = None
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    show_qr: bool | None = None
    show_signature: bool | None = None
    signatory_name: text_field(0, 120) | None = None  # type: ignore[valid-type]
    remind_before_days: int | None = Field(default=None, ge=1, le=14)
    items: list[ItemIn] | None = Field(default=None, max_length=50)
    ack_total_differs: bool | None = None
    total_differs_reason: text_field(5, 300) | None = None  # type: ignore[valid-type]


class InvoiceCreateIn(InvoiceFields):
    doc_type: DocType
    order_id: str | None = None
    quote_id: str | None = None
    parent_invoice_id: str | None = None
    currency: str | None = None
    credit_reason: text_field(5, 300) | None = None  # type: ignore[valid-type]


class InvoicePatchIn(InvoiceFields):
    version: int = Field(ge=1)


class CalculateIn(Strict):
    currency: str
    incoterm: str | None = None
    freight: str | None = None
    insurance: str | None = None
    discount: str | None = None
    items: list[ItemIn] = Field(max_length=50)


class SendIn(Strict):
    extra_emails: list[Email] = Field(default_factory=list, max_length=3)
    message_text: text_field(0, 1000) | None = None  # type: ignore[valid-type]


class MarkPaidIn(Strict):
    paid_on: date | None = None
    note: text_field(0, 300) | None = None  # type: ignore[valid-type]


class VoidIn(Strict):
    reason: text_field(5, 300)  # type: ignore[valid-type]


class CreditNoteIn(Strict):
    reason: text_field(5, 300)  # type: ignore[valid-type]
    items: list[ItemIn] = Field(min_length=1, max_length=50)


class InvoiceSettingsIn(Strict):
    default_template: Template = "classic"
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    default_terms: text_field(0, 1200) | None = None  # type: ignore[valid-type]
    default_message: text_field(0, 1000) | None = None  # type: ignore[valid-type]
    default_due_days: int = Field(default=30, ge=1, le=365)
    signatory_name: text_field(0, 120) | None = None  # type: ignore[valid-type]
    signatory_title: text_field(0, 120) | None = None  # type: ignore[valid-type]
    footer_text: text_field(0, 300) | None = None  # type: ignore[valid-type]
    show_qr: bool = True
    show_signature: bool = False


class BrandAssetIn(Strict):
    upload_token: str = Field(min_length=10, max_length=200)


class PlanRequestIn(Strict):
    plan_code: Literal["pro", "business"]
    contact_note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class PlanRequestStaffIn(Strict):
    status: Literal["awaiting_payment", "rejected"]
    staff_note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class PlanGrantIn(Strict):
    company_id: str
    plan_code: Literal["starter", "pro", "business"]
    months: int = Field(ge=1, le=36)
    reference: text_field(0, 120) | None = None  # type: ignore[valid-type]
    note: text_field(0, 300) | None = None  # type: ignore[valid-type]
    request_id: str | None = None


class ImportCreateIn(Strict):
    upload_token: str = Field(min_length=10, max_length=200)


class ImportRowPatchIn(Strict):
    name: text_field(0, 140) | None = None  # type: ignore[valid-type]
    category: text_field(0, 120) | None = None  # type: ignore[valid-type]
    hs_code: text_field(0, 12) | None = None  # type: ignore[valid-type]
    price: str | None = None
    unit: text_field(0, 20) | None = None  # type: ignore[valid-type]
    moq: str | None = None
    incoterm: text_field(0, 6) | None = None  # type: ignore[valid-type]
    description: text_field(0, 2000) | None = None  # type: ignore[valid-type]


class ImportPublishIn(Strict):
    only_ok: bool = True


class InvitationsIn(Strict):
    emails: list[Email] = Field(min_length=1, max_length=10)


class HistoryClaimIn(Strict):
    counterparty_name: text_field(2, 200)  # type: ignore[valid-type]
    counterparty_country: str = Field(pattern=r"^[A-Z]{2}$")
    counterparty_email: Email | None = None
    goods_summary: text_field(5, 500)  # type: ignore[valid-type]
    year: int = Field(ge=2000, le=2100)


class HistoryClaimStaffIn(Strict):
    status: Literal["in_review", "confirmed", "rejected"]
    reject_reason: text_field(0, 300) | None = None  # type: ignore[valid-type]


class ClaimAnswerIn(Strict):
    answer: Literal["confirm", "deny"]


class ShareSettingsIn(Strict):
    share_title: text_field(0, 70) | None = None  # type: ignore[valid-type]
    share_text: text_field(0, 160) | None = None  # type: ignore[valid-type]
    button_text: text_field(2, 30) | None = None  # type: ignore[valid-type]
    button_color: Literal["brand", "dark", "light"] = "brand"


class VisitIn(Strict):
    src: str | None = Field(default=None, max_length=12)

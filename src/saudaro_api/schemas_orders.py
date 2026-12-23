"""Module 4 request shapes (orders, payments, documents, disputes, reviews). Amounts travel as strings and are
read with `money.parse_amount`, so a float never touches money."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from saudaro_api.payment_details import BankDetails
from saudaro_api.schemas import Strict
from saudaro_api.textutil import text_field

AmountStr = str
ProofKind = Literal["transfer", "lc_copy"]
DisputeKind = Literal["not_shipped", "quality", "late", "payment", "documents", "other"]
Outcome = Literal["replacement", "partial_refund", "full_refund", "more_time"]
StorageMode = Literal["per_deal", "template"]
PayMethod = Literal["bank_transfer", "lc"]


class ProductionIn(Strict):
    progress: int = Field(ge=0, le=100)
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class ShipmentIn(Strict):
    booking_no: text_field(1, 60) | None = None  # type: ignore[valid-type]
    carrier: text_field(1, 80) | None = None  # type: ignore[valid-type]
    container_type: text_field(1, 20) | None = None  # type: ignore[valid-type]
    container_count: int | None = Field(default=None, ge=1, le=999)
    load_port_code: text_field(1, 12) | None = None  # type: ignore[valid-type]
    discharge_port_code: text_field(1, 12) | None = None  # type: ignore[valid-type]
    etd: date | None = None
    eta: date | None = None
    bl_number: text_field(1, 40) | None = None  # type: ignore[valid-type]
    tracking_url: text_field(1, 300) | None = None  # type: ignore[valid-type]


class InspectionIn(Strict):
    inspector: text_field(2, 120)  # type: ignore[valid-type]
    date: date
    place: text_field(0, 200) | None = None  # type: ignore[valid-type]
    result: Literal["passed", "failed"] | None = None


class ShippingInstructionsIn(Strict):
    consignee: text_field(2, 200)  # type: ignore[valid-type]
    notify_party: text_field(2, 200)  # type: ignore[valid-type]


class ShipIn(Strict):
    ack_unpaid: bool = False
    ack_issues: bool = False


class CancelIn(Strict):
    reason: Literal["seller_cannot_ship", "cannot_pay", "terms_changed", "other"]
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class PaymentSettingsIn(Strict):
    methods: list[PayMethod] = Field(default_factory=list, max_length=2)
    usual_terms: text_field(0, 200) | None = None  # type: ignore[valid-type]
    storage_mode: StorageMode = "per_deal"
    require_reauth: bool = False
    details: BankDetails | None = None


class ReauthIn(Strict):
    password: str = Field(min_length=1, max_length=200)


class InstructionsIn(Strict):
    use_template: bool = False
    details: BankDetails | None = None


class RevealIn(Strict):
    field: Literal["holder", "bank", "account", "swift"]


class ProofIn(Strict):
    kind: ProofKind = "transfer"
    amount: AmountStr
    currency: str = Field(min_length=3, max_length=3)
    paid_on: date
    bank_reference: text_field(0, 100) | None = None  # type: ignore[valid-type]
    file_token: str = Field(min_length=10, max_length=2000)


class DecisionIn(Strict):
    decision: Literal["received", "different_amount", "not_received"]
    received_amount: AmountStr | None = None
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class LcPaidIn(Strict):
    received_amount: AmountStr


class RefundSentIn(Strict):
    sent_on: date
    bank_reference: text_field(0, 100) | None = None  # type: ignore[valid-type]
    file_token: str | None = Field(default=None, min_length=10, max_length=2000)


class DocumentFileIn(Strict):
    file_token: str = Field(min_length=10, max_length=2000)
    is_draft: bool = False
    issue_date: date | None = None
    reference_no: text_field(0, 60) | None = None  # type: ignore[valid-type]
    parties: dict[str, str] | None = None
    hs_code: text_field(0, 20) | None = None  # type: ignore[valid-type]
    quantity: AmountStr | None = None
    unit: text_field(0, 20) | None = None  # type: ignore[valid-type]
    ack_issues: bool = False


class DisputeIn(Strict):
    kind: DisputeKind
    description: text_field(20, 3000)  # type: ignore[valid-type]
    preferred_outcome: Outcome
    amount_affected: AmountStr | None = None
    send: bool = False


class DisputePatch(Strict):
    kind: DisputeKind | None = None
    description: text_field(20, 3000) | None = None  # type: ignore[valid-type]
    preferred_outcome: Outcome | None = None
    amount_affected: AmountStr | None = None


class EvidenceIn(Strict):
    file_token: str = Field(min_length=10, max_length=2000)
    kind: Literal["photo", "report", "document"] = "document"
    note: text_field(0, 500) | None = None  # type: ignore[valid-type]


class DisputeReplyIn(Strict):
    text: text_field(20, 3000)  # type: ignore[valid-type]


class ProposalDecisionIn(Strict):
    decision: Literal["accept", "reject"]


class ReviewIn(Strict):
    quality: int | None = Field(default=None, ge=1, le=5)
    as_described: int | None = Field(default=None, ge=1, le=5)
    communication: int | None = Field(default=None, ge=1, le=5)
    shipping_time: int | None = Field(default=None, ge=1, le=5)
    would_order_again: Literal["yes", "maybe", "no"] | None = None
    title: text_field(0, 80) | None = None  # type: ignore[valid-type]
    body: text_field(0, 2000) | None = None  # type: ignore[valid-type]
    show_name: bool = False
    photo_tokens: list[str] = Field(default_factory=list, max_length=4)


class ReviewReplyIn(Strict):
    body: text_field(5, 1000)  # type: ignore[valid-type]


class ReviewReportIn(Strict):
    reason: text_field(5, 500)  # type: ignore[valid-type]


class StaffProposalIn(Strict):
    outcome: Outcome
    amount: AmountStr | None = None
    reason: text_field(10, 2000)  # type: ignore[valid-type]
    decide_by: datetime | None = None


class StaffEvidenceRequestIn(Strict):
    side: Literal["buyer", "seller"]
    note: text_field(5, 1000)  # type: ignore[valid-type]


class StaffCloseIn(Strict):
    reason: text_field(10, 2000)  # type: ignore[valid-type]


class StaffHideIn(Strict):
    reason: text_field(10, 500)  # type: ignore[valid-type]

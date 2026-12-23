"""Module 4 tables (mirrors migrations/versions/0007_orders_payments_disputes.py)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Integer, LargeBinary, Numeric, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from saudaro_api.models import _NOW, UUID, _AppTable


class NumberCounter(_AppTable):
    __tablename__ = "number_counters"
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last: Mapped[int] = mapped_column(Integer, server_default="0")


class Order(_AppTable):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    number: Mapped[str] = mapped_column(Text)
    deal_id: Mapped[str] = mapped_column(UUID)
    buyer_company_id: Mapped[str] = mapped_column(UUID)
    seller_company_id: Mapped[str] = mapped_column(UUID)
    store_id: Mapped[str | None] = mapped_column(UUID)
    rfq_id: Mapped[str | None] = mapped_column(UUID)
    thread_id: Mapped[str | None] = mapped_column(UUID)
    product_title: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    unit: Mapped[str] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    incoterm: Mapped[str] = mapped_column(Text)
    load_port: Mapped[str | None] = mapped_column(Text)
    discharge_port: Mapped[str | None] = mapped_column(Text)
    hs_code: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str] = mapped_column(Text)
    payment_terms_text: Mapped[str | None] = mapped_column(Text)
    payment_method: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="confirmed")
    dispute_open: Mapped[bool] = mapped_column(Boolean, server_default="false")
    payment_on_hold: Mapped[bool] = mapped_column(Boolean, server_default="false")
    inspection_agreed: Mapped[bool] = mapped_column(Boolean, server_default="false")
    sea_freight: Mapped[bool] = mapped_column(Boolean, server_default="true")
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    ship_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_complete_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_by: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancel_note: Mapped[str | None] = mapped_column(Text)
    related_party: Mapped[bool] = mapped_column(Boolean, server_default="false")
    terms_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class OrderMilestone(_AppTable):
    __tablename__ = "order_milestones"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    code: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_by: Mapped[str | None] = mapped_column(UUID)
    progress: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    inspector: Mapped[str | None] = mapped_column(Text)
    inspection_date: Mapped[date | None] = mapped_column(Date)
    inspection_place: Mapped[str | None] = mapped_column(Text)


class OrderEvent(_AppTable):
    __tablename__ = "order_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    actor_company_id: Mapped[str | None] = mapped_column(UUID)
    actor_user_id: Mapped[str | None] = mapped_column(UUID)
    text_key: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class OrderTask(_AppTable):
    __tablename__ = "order_tasks"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    side: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    ref_id: Mapped[str | None] = mapped_column(UUID)
    title_key: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, server_default="open")
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class Shipment(_AppTable):
    __tablename__ = "shipments"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    booking_no: Mapped[str | None] = mapped_column(Text)
    carrier: Mapped[str | None] = mapped_column(Text)
    container_type: Mapped[str | None] = mapped_column(Text)
    container_count: Mapped[int | None] = mapped_column(Integer)
    load_port_code: Mapped[str | None] = mapped_column(Text)
    discharge_port_code: Mapped[str | None] = mapped_column(Text)
    etd: Mapped[date | None] = mapped_column(Date)
    eta: Mapped[date | None] = mapped_column(Date)
    consignee_name: Mapped[str | None] = mapped_column(Text)
    notify_party_name: Mapped[str | None] = mapped_column(Text)
    shipping_instructions_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bl_number: Mapped[str | None] = mapped_column(Text)
    tracking_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class PaymentSettings(_AppTable):
    __tablename__ = "company_payment_settings"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    company_id: Mapped[str] = mapped_column(UUID)
    methods: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    usual_terms: Mapped[str | None] = mapped_column(Text)
    storage_mode: Mapped[str] = mapped_column(Text, server_default="per_deal")
    details_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    details_version: Mapped[int] = mapped_column(Integer, server_default="0")
    details_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    show_only_after_deal: Mapped[bool] = mapped_column(Boolean, server_default="true")
    change_warning_hours: Mapped[int] = mapped_column(Integer, server_default="48")
    require_reauth: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class PaymentInstruction(_AppTable):
    __tablename__ = "payment_instructions"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    version: Mapped[int] = mapped_column(Integer)
    details_enc: Mapped[bytes] = mapped_column(LargeBinary)
    reference: Mapped[str] = mapped_column(Text)
    shared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    shared_by: Mapped[str] = mapped_column(UUID)
    buyer_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    buyer_ack_by: Mapped[str | None] = mapped_column(UUID)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentStep(_AppTable):
    __tablename__ = "payment_milestones"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    position: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(Text)
    percent: Mapped[int] = mapped_column(Integer)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    trigger: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="locked")
    held_from: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overdue_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_soon_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[str | None] = mapped_column(UUID)
    reference: Mapped[str] = mapped_column(Text)


class PaymentProof(_AppTable):
    __tablename__ = "payment_proofs"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    milestone_id: Mapped[str] = mapped_column(UUID)
    order_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text, server_default="transfer")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    paid_on: Mapped[date] = mapped_column(Date)
    bank_reference: Mapped[str | None] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)
    file_sha256: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    file_mime: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    submitted_by: Mapped[str] = mapped_column(UUID)
    decided_by: Mapped[str | None] = mapped_column(UUID)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    seller_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class Refund(_AppTable):
    __tablename__ = "refunds"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    dispute_id: Mapped[str | None] = mapped_column(UUID)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="owed")
    proof_file_key: Mapped[str | None] = mapped_column(Text)
    sent_on: Mapped[date | None] = mapped_column(Date)
    bank_reference: Mapped[str | None] = mapped_column(Text)
    sent_by: Mapped[str | None] = mapped_column(UUID)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class OrderDocument(_AppTable):
    __tablename__ = "order_documents"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    code: Mapped[str] = mapped_column(Text)
    phase: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text)
    uploader: Mapped[str] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(Boolean, server_default="true")
    status: Mapped[str] = mapped_column(Text, server_default="needed")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_file_id: Mapped[str | None] = mapped_column(UUID)
    needs_acceptance: Mapped[bool] = mapped_column(Boolean, server_default="false")


class OrderDocumentFile(_AppTable):
    __tablename__ = "order_document_files"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    document_id: Mapped[str] = mapped_column(UUID)
    order_id: Mapped[str] = mapped_column(UUID)
    version: Mapped[int] = mapped_column(Integer)
    file_key: Mapped[str] = mapped_column(Text)
    file_sha256: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(Integer)
    mime: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    issue_date: Mapped[date | None] = mapped_column(Date)
    reference_no: Mapped[str | None] = mapped_column(Text)
    parties: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    hs_code: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(15, 3))
    unit: Mapped[str | None] = mapped_column(Text)
    is_draft: Mapped[bool] = mapped_column(Boolean, server_default="false")
    uploaded_by: Mapped[str] = mapped_column(UUID)
    uploaded_side: Mapped[str] = mapped_column(Text)
    signed_by_buyer_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    signed_by_seller_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class OrderDocumentIssue(_AppTable):
    __tablename__ = "order_document_issues"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    document_id: Mapped[str] = mapped_column(UUID)
    rule: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text, server_default="warning")
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    status: Mapped[str] = mapped_column(Text, server_default="open")
    acknowledged_by: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class Dispute(_AppTable):
    __tablename__ = "disputes"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    number: Mapped[str] = mapped_column(Text)
    order_id: Mapped[str] = mapped_column(UUID)
    raised_by_company_id: Mapped[str] = mapped_column(UUID)
    against_company_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    preferred_outcome: Mapped[str] = mapped_column(Text)
    amount_affected: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    reply_text: Mapped[str | None] = mapped_column(Text)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposal_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposal_revisions: Mapped[int] = mapped_column(Integer, server_default="0")
    reminded_3: Mapped[bool] = mapped_column(Boolean, server_default="false")
    reminded_1: Mapped[bool] = mapped_column(Boolean, server_default="false")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolution_note: Mapped[str | None] = mapped_column(Text)
    snapshot_key: Mapped[str | None] = mapped_column(Text)
    snapshot_sha256: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class DisputeEvidence(_AppTable):
    __tablename__ = "dispute_evidence"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    dispute_id: Mapped[str] = mapped_column(UUID)
    side: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)
    file_sha256: Mapped[str] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[str | None] = mapped_column(UUID)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class DisputeEvent(_AppTable):
    __tablename__ = "dispute_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    dispute_id: Mapped[str] = mapped_column(UUID)
    kind: Mapped[str] = mapped_column(Text)
    actor_company_id: Mapped[str | None] = mapped_column(UUID)
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class DisputeProposal(_AppTable):
    __tablename__ = "dispute_proposals"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    dispute_id: Mapped[str] = mapped_column(UUID)
    outcome: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    proposed_by_staff_id: Mapped[str] = mapped_column(UUID)
    buyer_decision: Mapped[str] = mapped_column(Text, server_default="pending")
    seller_decision: Mapped[str] = mapped_column(Text, server_default="pending")
    decide_by: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    superseded: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class OrderReview(_AppTable):
    __tablename__ = "order_reviews"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    order_id: Mapped[str] = mapped_column(UUID)
    store_id: Mapped[str] = mapped_column(UUID)
    buyer_company_id: Mapped[str] = mapped_column(UUID)
    quality: Mapped[int | None] = mapped_column(Integer)
    as_described: Mapped[int | None] = mapped_column(Integer)
    communication: Mapped[int | None] = mapped_column(Integer)
    shipping_time: Mapped[int | None] = mapped_column(Integer)
    would_order_again: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    photos: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    show_name: Mapped[bool] = mapped_column(Boolean, server_default="false")
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    public_review_id: Mapped[str | None] = mapped_column(UUID)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class ReviewReply(_AppTable):
    __tablename__ = "review_replies"
    id: Mapped[str] = mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))
    review_id: Mapped[str] = mapped_column(UUID)
    store_id: Mapped[str] = mapped_column(UUID)
    body: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(UUID)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_NOW)


class UserReauth(_AppTable):
    __tablename__ = "user_reauth"
    user_id: Mapped[str] = mapped_column(UUID, primary_key=True)
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))

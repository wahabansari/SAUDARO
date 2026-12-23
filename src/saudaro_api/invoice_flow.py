"""Invoices, part 2: send, resend, view, accept, void, credit notes and the order links (sections 4 and 5.2 to 5.5)."""

import secrets
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import document_core as dc
from saudaro_api import entitlements as ent
from saudaro_api import invoice_calc as calc
from saudaro_api import invoice_core as ic
from saudaro_api import invoice_pdf
from saudaro_api import order_base as ob
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.logging import get_logger
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m5 import (
    BrandAsset,
    EmailSuppression,
    Invoice,
    InvoiceItem,
    InvoiceRecipient,
    InvoiceReminder,
)
from saudaro_api.models_orders import Order, PaymentStep
from saudaro_api.notify import notify
from saudaro_api.order_files import Staged
from saudaro_api.payment_core import settings_ctx
from saudaro_api.payment_details import unseal
from saudaro_api.realtime import notify_event
from saudaro_api.rfq_core import field_errors
from saudaro_api.schemas_m5 import CreditNoteIn, MarkPaidIn, SendIn
from saudaro_api.security import sha256_hex
from saudaro_api.services import Services
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

log = get_logger(__name__)

SLOTS = {"proforma": "proforma_invoice", "commercial": "commercial_invoice"}
RESENDS_PER_DAY = 3
CREDITABLE = ("sent", "viewed", "accepted", "overdue", "paid")
RECIPIENT_ROLES = ("owner", "admin", "sales")


def require_writer(member: Member) -> None:
    if member.role not in ic.WRITE_ROLES:
        raise ob.forbidden()


def require_admin(member: Member) -> None:
    if member.role not in ic.ADMIN_ROLES:
        raise ob.forbidden("Only an owner or admin can do this.")


async def _emit(session: AsyncSession, inv: Invoice, event: str = "invoice.updated") -> None:
    await notify_event(
        session,
        event,
        companies=[inv.company_id, inv.client_company_id],
        data={"invoice_id": inv.id, "status": inv.status},
    )


async def _tell(session: AsyncSession, inv: Invoice, to: str, kind: str, *, exclude: str | None = None) -> None:
    other = inv.client_company_id if to == "client" else inv.company_id
    actor = inv.company_id if to == "client" else inv.client_company_id
    await notify(session, [other], kind, {"invoice_id": inv.id, "invoice_number": inv.number}, actor=actor,
                 exclude_user=exclude)  # fmt: skip


# ------------------------------------------------------------------ the document
async def _assets(
    svc: Services, session: AsyncSession, company_id: str, features: dict[str, Any]
) -> dict[str, bytes | None]:
    rows = (await session.execute(select(BrandAsset).where(BrandAsset.company_id == company_id))).scalars().all()
    out: dict[str, bytes | None] = {}
    for row in rows:
        if not features.get(row.kind):
            continue
        try:
            out[row.kind] = await svc.storage.get(DEAL_BUCKET, row.storage_path)
        except Exception:
            log.warning("brand_asset_unavailable", kind=row.kind)
    return out


async def _bank(svc: Services, session: AsyncSession, company_id: str) -> dict[str, str] | None:
    from saudaro_api.models_orders import PaymentSettings

    row = (
        await session.execute(select(PaymentSettings).where(PaymentSettings.company_id == company_id))
    ).scalar_one_or_none()
    if row is None or row.details_enc is None:
        return None
    data = unseal(svc.crypto, row.details_enc, context=settings_ctx(company_id))
    return {
        "holder": str(data["holder"]), "bank": str(data["bank"]), "swift": str(data["swift"]),
        "account_masked": calc.mask_iban(str(data["account"])),
    }  # fmt: skip


def _company_tax(svc: Services, company: Company) -> str | None:
    if company.tax_no_enc is None:
        return None
    try:
        return svc.crypto.decrypt(company.tax_no_enc, context=f"company:{company.id}:tax_no")
    except Exception:
        return None


async def snapshot_of(
    svc: Services, session: AsyncSession, inv: Invoice, items: list[InvoiceItem], *, number: str | None,
    token: str | None, status_label: str | None = None,
) -> tuple[dict[str, Any], dict[str, bytes | None]]:  # fmt: skip
    """Everything the PDF needs, frozen as plain text. After sending, the PDF never reads live tables again."""
    seller = (await session.execute(select(Company).where(Company.id == inv.company_id))).scalar_one()
    plan = await ent.plan_of(session, inv.company_id)
    cfg = await ic.settings_of(session, inv.company_id)
    features = plan.features
    template = inv.template if inv.template in features.get("templates", ["classic"]) else "classic"
    order = (await session.execute(select(Order).where(Order.id == inv.order_id))).scalar_one_or_none()
    parent = None
    if inv.parent_invoice_id:
        parent = (await session.execute(select(Invoice.number).where(Invoice.id == inv.parent_invoice_id))).scalar_one()
    base = str(svc.settings.app_base_url).rstrip("/")
    tax = svc.crypto.decrypt(inv.bill_to_tax_no_enc, context=ic.tax_ctx(inv.id)) if inv.bill_to_tax_no_enc else None
    snap: dict[str, Any] = {
        "doc_type": inv.doc_type, "number": number or "DRAFT", "status_label": status_label,
        "issue_date": str(inv.issue_date), "valid_until": str(inv.valid_until) if inv.valid_until else None,
        "due_date": str(inv.due_date) if inv.due_date else None, "currency": inv.currency,
        "seller": {"name": seller.legal_name, "address": ", ".join(p for p in (seller.address, seller.city) if p),
                   "country": seller.country, "tax_no": _company_tax(svc, seller)},
        "buyer": {"name": inv.bill_to_name, "address": inv.bill_to_address, "tax_no": tax},
        "items": [
            {"position": i.position, "description": i.description, "hs_code": i.hs_code, "quantity": str(i.quantity.normalize()),
             "unit": i.unit, "unit_price": str(i.unit_price.normalize()) if i.unit_price == i.unit_price.to_integral() else str(i.unit_price),
             "amount": str(i.amount)}
            for i in items
        ],
        "subtotal": str(inv.subtotal), "freight": str(inv.freight), "insurance": str(inv.insurance),
        "discount": str(inv.discount), "freight_shown": inv.freight > 0, "insurance_shown": inv.insurance > 0,
        "discount_shown": inv.discount > 0, "total": str(inv.total), "total_words": inv.total_words,
        "incoterm": inv.incoterm, "incoterm_place": inv.incoterm_place, "payment_terms": inv.payment_terms_code,
        "order_number": order.number if order else None, "parent_number": parent, "credit_reason": inv.credit_reason,
        "bank": await _bank(svc, session, inv.company_id) if inv.doc_type != "credit_note" else None,
        "terms_text": inv.terms_text, "message_text": inv.message_text, "template": template,
        "accent_color": inv.accent_color if features.get("accent") else None,
        "show_qr": inv.show_qr and token is not None, "show_signature": inv.show_signature and bool(features.get("signature")),
        "signatory_name": inv.signatory_name, "signatory_title": cfg.signatory_title if cfg else None,
        "footer_text": (cfg.footer_text if cfg and features.get("footer") else None),
        "verify_url": f"{base}/verify/invoice/{token}" if token else None,
        "powered_by": bool(features.get("powered_by", True)),
        "legal_notice": "This document is issued by the seller named above. SAUDARO is not a party to the sale.",
    }  # fmt: skip
    return snap, await _assets(svc, session, inv.company_id, features)


async def preview_pdf(svc: Services, session: AsyncSession, inv: Invoice) -> bytes:
    items = await ic.items_of(session, inv.id)
    snap, assets = await snapshot_of(svc, session, inv, items, number=inv.number, token=None, status_label="DRAFT")
    return await invoice_pdf.render_pdf(snap, assets=assets)


# ------------------------------------------------------------------ send
async def _recipients(
    session: AsyncSession, inv: Invoice, extras: list[str]
) -> tuple[list[tuple[str | None, str, str]], list[str]]:  # fmt: skip
    rows = (
        await session.execute(
            select(Profile.id, Profile.email)
            .join(CompanyMember, CompanyMember.user_id == Profile.id)
            .where(
                CompanyMember.company_id == inv.client_company_id,
                CompanyMember.status == "active",
                CompanyMember.role.in_(RECIPIENT_ROLES),
                Profile.email.is_not(None),
            )
        )
    ).all()
    members: list[tuple[str | None, str, str]] = [(r[0], str(r[1]), "member") for r in rows]
    known = {m[1].lower() for m in members}
    bad: list[str] = []
    out = list(members)
    for email in dict.fromkeys(e.lower() for e in extras):
        if email in known:
            continue
        hashed = sha256_hex(email)
        banned = (
            await session.execute(select(EmailSuppression.email_hash).where(EmailSuppression.email_hash == hashed))
        ).first()
        if banned:
            bad.append(email)
        else:
            out.append((None, email, "extra"))
    return out, bad


async def _check_ready(
    session: AsyncSession, inv: Invoice, items: list[InvoiceItem], order: Order | None
) -> None:  # fmt: skip
    errors: list[dict[str, str]] = []
    if not items:
        errors.append({"field": "items", "message": "Add at least one item."})
    if inv.total <= 0:
        errors.append({"field": "total", "message": "The total must be above 0."})
    if inv.doc_type == "proforma" and inv.valid_until is None:
        errors.append({"field": "valid_until", "message": "Choose how long this offer stays valid."})
    if inv.doc_type == "commercial" and inv.due_date is None:
        errors.append({"field": "due_date", "message": "Choose the payment due date."})
    if not inv.bill_to_name or not inv.bill_to_address:
        errors.append({"field": "bill_to_name", "message": "Add who the invoice is for."})
    if errors:
        raise field_errors(errors)
    if inv.doc_type == "credit_note":
        if inv.parent_invoice_id is None:
            raise ic.locked("A credit note needs the invoice it corrects.")
        others = await ic.credit_notes_total(session, inv.parent_invoice_id) - inv.total
        parent_total = (
            await session.execute(select(Invoice.total).where(Invoice.id == inv.parent_invoice_id))
        ).scalar_one()
        if inv.total > parent_total - others:
            raise AppError("CREDIT_TOO_HIGH", "The credit is more than what is left on the invoice.", 422,
                           extra={"left": str(parent_total - others)})  # fmt: skip
    elif order is not None:
        if order.status == "cancelled":
            raise AppError("ORDER_NOT_INVOICEABLE", "This order was cancelled.", 409)
        if order.currency != inv.currency:
            raise AppError("CURRENCY_MISMATCH", "The invoice must use the order's currency.", 422)
        if inv.total != order.total and not inv.total_differs_reason:
            raise AppError("TOTAL_DIFFERS_FROM_ORDER", "The total differs from the order. Confirm it with a reason.", 422,
                           extra={"order_total": str(order.total)})  # fmt: skip


async def _next_number(session: AsyncSession, inv: Invoice) -> str:
    year = datetime.now(UTC).year
    row = (
        await session.execute(
            text(
                "INSERT INTO app.invoice_sequences (company_id, doc_type, year, last_no) VALUES (:c, :t, :y, 1) "
                "ON CONFLICT (company_id, doc_type, year) DO UPDATE SET last_no = app.invoice_sequences.last_no + 1 "
                "RETURNING last_no"
            ),
            {"c": inv.company_id, "t": inv.doc_type, "y": year},
        )
    ).one()
    return f"{calc.PREFIX[inv.doc_type]}-{year}-{int(row[0]):04d}"


async def _fill_slot(session: AsyncSession, inv: Invoice, member: Member, staged: Staged) -> None:
    code = SLOTS.get(inv.doc_type)
    if not code or not inv.order_id:
        return
    try:
        async with session.begin_nested():
            order, _ = await ob.load_order(session, inv.order_id, inv.company_id)
            slot = await dc.slot_of(session, order.id, code)
            await dc.add_file(
                session, order, ob.SELLER, member, slot, staged, is_draft=False, issue_date=inv.issue_date,
                reference_no=inv.number, parties=None, hs_code=None, quantity=None, unit=None, ack_issues=False,
            )  # fmt: skip
    except AppError as exc:
        log.warning("invoice_slot_skipped", code=exc.code)


async def send(
    session: AsyncSession, svc: Services, member: Member, invoice_id: str, body: SendIn
) -> dict[str, Any]:  # fmt: skip
    require_writer(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if inv.status != "draft":
        raise ic.locked("This invoice was already sent. Use resend.")
    items = await ic.items_of(session, inv.id)
    order = (await session.execute(select(Order).where(Order.id == inv.order_id))).scalar_one_or_none()
    await _check_ready(session, inv, items, order)
    recipients, blocked = await _recipients(session, inv, [str(e) for e in body.extra_emails])
    if blocked:
        raise AppError("RECIPIENT_NOT_ALLOWED", "One address cannot receive invoices.", 422, extra={"emails": blocked})
    if not recipients:
        raise AppError("RECIPIENT_NOT_ALLOWED", "The buyer has nobody who can receive invoices yet.", 422)
    if inv.doc_type != "credit_note":
        await ent.consume(session, inv.company_id, "invoices")
    token = secrets.token_urlsafe(16)
    inv.number = await _next_number(session, inv)
    if body.message_text is not None:
        inv.message_text = body.message_text
    snap, assets = await snapshot_of(svc, session, inv, items, number=inv.number, token=token)
    pdf = await invoice_pdf.render_pdf(snap, assets=assets)
    path = f"invoices/{inv.company_id}/{inv.id}.pdf"
    try:
        await svc.storage.put(DEAL_BUCKET, path, pdf, "application/pdf")
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Nothing was sent.", 503) from None
    now = datetime.now(UTC)
    inv.status, inv.sent_at, inv.snapshot = "sent", now, snap
    inv.pdf_path, inv.pdf_sha256, inv.verify_token_hash = path, sha256_hex(pdf.hex()), sha256_hex(token)
    inv.updated_at = now
    await session.flush()
    for user_id, email, kind in recipients:
        session.add(InvoiceRecipient(invoice_id=inv.id, user_id=user_id, email=email, kind=kind))
        if kind == "extra":
            session.add(Outbox(kind="invoice.email", payload={"invoice_id": inv.id, "email": email, "event": "sent"}))
    await _add_reminder(session, inv)
    await ic.add_event(session, inv, "sent", member.user_id, recipients=len(recipients))
    await _fill_slot(
        session, inv, member, Staged(path, inv.pdf_sha256, len(pdf), "application/pdf", f"{inv.number}.pdf")
    )
    await _tell(session, inv, "client", "invoice.sent")
    await _emit(session, inv, "invoice.sent")
    return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)


async def _add_reminder(session: AsyncSession, inv: Invoice) -> None:
    target = inv.due_date if inv.doc_type == "commercial" else inv.valid_until
    if not inv.remind_before_days or target is None:
        return
    moment = datetime.combine(target - timedelta(days=inv.remind_before_days), time(8, 0), tzinfo=UTC)
    if moment > datetime.now(UTC):
        session.add(InvoiceReminder(invoice_id=inv.id, remind_at=moment))


async def resend(session: AsyncSession, svc: Services, member: Member, invoice_id: str) -> dict[str, Any]:
    require_writer(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if inv.status not in ("sent", "viewed", "accepted", "overdue") or inv.doc_type == "credit_note":
        raise ic.locked("This invoice cannot be sent again.")
    today = ic.today()
    count = inv.resend_count if inv.last_resend_day == today else 0
    if count >= RESENDS_PER_DAY:
        raise AppError("RESEND_LIMIT", "You can send an invoice again 3 times a day.", 429)
    inv.resend_count, inv.last_resend_day = count + 1, today
    await session.flush()
    await ic.add_event(session, inv, "resent", member.user_id)
    await _tell(session, inv, "client", "invoice.resent")
    return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)


async def pdf_link(session: AsyncSession, svc: Services, member: Member, invoice_id: str) -> dict[str, Any]:
    inv, _ = await ic.load(session, invoice_id, member.company_id)
    if inv.pdf_path is None:
        raise ob.not_found()
    url = await svc.storage.signed_url(DEAL_BUCKET, inv.pdf_path)
    return {"url": url, "expires_in": 60, "file_name": f"{inv.number}.pdf"}


# ------------------------------------------------------------------ the buyer's side
async def mark_viewed(session: AsyncSession, inv: Invoice, member: Member) -> None:
    if inv.status != "sent":
        return
    inv.status, inv.first_viewed_at = "viewed", datetime.now(UTC)
    await session.flush()
    await ic.add_event(session, inv, "viewed", member.user_id)
    await _tell(session, inv, "issuer", "invoice.viewed")
    await _emit(session, inv)


async def accept(session: AsyncSession, svc: Services, member: Member, invoice_id: str) -> dict[str, Any]:
    require_writer(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.CLIENT:
        raise ob.forbidden("Only the buyer can accept a proforma.")
    if inv.doc_type != "proforma" or inv.status not in ("sent", "viewed"):
        raise ic.locked("This invoice cannot be accepted.")
    if inv.valid_until is not None and inv.valid_until < ic.today():
        raise ic.locked("This proforma has expired.")
    inv.status, inv.accepted_at, inv.accepted_by = "accepted", datetime.now(UTC), member.user_id
    await session.flush()
    await ic.add_event(session, inv, "accepted", member.user_id)
    if inv.order_id:
        try:
            async with session.begin_nested():
                order, _ = await ob.load_order(session, inv.order_id, member.company_id)
                slot = await dc.slot_of(session, order.id, "proforma_invoice")
                await dc.accept(session, order, ob.BUYER, member, slot)
        except AppError as exc:
            log.warning("invoice_accept_slot_skipped", code=exc.code)
    await _tell(session, inv, "issuer", "invoice.accepted")
    await _emit(session, inv)
    return await ic.view(session, svc.crypto, inv, ic.CLIENT, member.role)


# ------------------------------------------------------------------ payment, void, credit notes
async def mark_paid(
    session: AsyncSession, svc: Services, member: Member, invoice_id: str, body: MarkPaidIn
) -> dict[str, Any]:
    require_writer(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if inv.status == "paid":
        raise AppError("INVOICE_PAID", "This invoice is already paid.", 409)
    if inv.doc_type != "commercial" or inv.status not in ic.LIVE:
        raise ic.locked("Only an open commercial invoice can be marked paid.")
    if inv.order_id:
        steps = (
            await session.execute(
                select(func.count()).select_from(PaymentStep).where(PaymentStep.order_id == inv.order_id)
            )
        ).scalar_one()
        if steps:
            raise AppError("PAID_VIA_ORDER", "This invoice is paid when the order's payments are confirmed.", 409)
    await _set_paid(session, inv, member.user_id, body.note, body.paid_on)
    return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)


async def _set_paid(
    session: AsyncSession, inv: Invoice, user_id: str | None, note: str | None, on: date | None = None
) -> None:
    moment = datetime.combine(on, time(12, 0), tzinfo=UTC) if on else datetime.now(UTC)
    inv.status, inv.paid_at, inv.paid_amount, inv.paid_note = "paid", moment, inv.total, note
    await session.flush()
    await ic.add_event(session, inv, "paid", user_id, note=note or "")
    await _tell(session, inv, "client", "invoice.paid")
    await _emit(session, inv)


async def void(session: AsyncSession, svc: Services, member: Member, invoice_id: str, reason: str) -> dict[str, Any]:
    require_admin(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if inv.status == "paid":
        raise AppError("INVOICE_PAID", "A paid invoice cannot be voided. Issue a credit note.", 409)
    if inv.status in ("draft", "void"):
        raise ic.locked("This invoice cannot be voided.")
    await _void(session, inv, member.user_id, reason)
    return await ic.view(session, svc.crypto, inv, ic.ISSUER, member.role)


async def _void(session: AsyncSession, inv: Invoice, user_id: str | None, reason: str) -> None:
    inv.status, inv.void_at, inv.void_reason = "void", datetime.now(UTC), reason
    await session.flush()
    await session.execute(delete(InvoiceReminder).where(InvoiceReminder.invoice_id == inv.id))
    await ic.add_event(session, inv, "voided", user_id, reason=reason)
    await _tell(session, inv, "client", "invoice.void")
    await _emit(session, inv)


async def create_credit_note(
    session: AsyncSession, svc: Services, member: Member, invoice_id: str, body: CreditNoteIn
) -> dict[str, Any]:  # fmt: skip
    require_admin(member)
    parent, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if parent.doc_type == "credit_note" or parent.status not in CREDITABLE:
        raise AppError("CREDIT_BAD_PARENT", "A credit note needs a sent invoice.", 409)
    lines = ic.lines_of(body.items)
    totals = ic.totals_for(lines, parent.currency, None, None, None, None)
    left = parent.total - await ic.credit_notes_total(session, parent.id)
    if totals.total > left:
        raise AppError(
            "CREDIT_TOO_HIGH", "The credit is more than what is left on the invoice.", 422, extra={"left": str(left)}
        )
    note = Invoice(
        company_id=parent.company_id, client_company_id=parent.client_company_id, order_id=parent.order_id,
        doc_type="credit_note", currency=parent.currency, issue_date=ic.today(), parent_invoice_id=parent.id,
        credit_reason=body.reason, bill_to_name=parent.bill_to_name, bill_to_address=parent.bill_to_address,
        bill_to_tax_no_enc=None, template=parent.template, accent_color=parent.accent_color, show_qr=parent.show_qr,
        signatory_name=parent.signatory_name, created_by=member.user_id,
    )  # fmt: skip
    session.add(note)
    await session.flush()
    if parent.bill_to_tax_no_enc:
        tax = svc.crypto.decrypt(parent.bill_to_tax_no_enc, context=ic.tax_ctx(parent.id))
        note.bill_to_tax_no_enc = svc.crypto.encrypt(tax, context=ic.tax_ctx(note.id))
    for n, (line, amount) in enumerate(zip(lines, totals.amounts, strict=True), start=1):
        session.add(InvoiceItem(invoice_id=note.id, position=n, description=line.description, hs_code=line.hs_code,
                                quantity=line.quantity, unit=line.unit, unit_price=line.unit_price, amount=amount))  # fmt: skip
    note.subtotal, note.total, note.total_words = totals.subtotal, totals.total, totals.words
    await session.flush()
    await ic.add_event(session, note, "created", member.user_id)
    await ic.add_event(session, parent, "credit_note", member.user_id, credit_note_id=note.id)
    return await ic.view(session, svc.crypto, note, ic.ISSUER, member.role)


async def duplicate(session: AsyncSession, svc: Services, member: Member, invoice_id: str) -> dict[str, Any]:
    require_writer(member)
    src, side = await ic.load(session, invoice_id, member.company_id)
    if side != ic.ISSUER or src.doc_type == "credit_note":
        raise ob.forbidden()
    if src.order_id:
        order = (await session.execute(select(Order).where(Order.id == src.order_id))).scalar_one()
        if order.status == "cancelled":
            raise AppError("ORDER_NOT_INVOICEABLE", "This order was cancelled.", 409)
    issue = ic.today()
    copy = Invoice(
        company_id=src.company_id, client_company_id=src.client_company_id, order_id=src.order_id, doc_type=src.doc_type,
        currency=src.currency, issue_date=issue, incoterm=src.incoterm, incoterm_place=src.incoterm_place,
        payment_terms_code=src.payment_terms_code, port_of_loading=src.port_of_loading,
        lead_time_days=src.lead_time_days, bill_to_name=src.bill_to_name, bill_to_address=src.bill_to_address,
        freight=src.freight, insurance=src.insurance, discount=src.discount, subtotal=src.subtotal, total=src.total,
        total_words=src.total_words, terms_text=src.terms_text, message_text=src.message_text, template=src.template,
        accent_color=src.accent_color, show_qr=src.show_qr, show_signature=src.show_signature,
        signatory_name=src.signatory_name, remind_before_days=src.remind_before_days,
        total_differs_reason=src.total_differs_reason, created_by=member.user_id,
        valid_until=issue + timedelta(days=30) if src.doc_type == "proforma" else None,
        due_date=issue + timedelta(days=30) if src.doc_type == "commercial" else None,
    )  # fmt: skip
    session.add(copy)
    await session.flush()
    if src.bill_to_tax_no_enc:
        tax = svc.crypto.decrypt(src.bill_to_tax_no_enc, context=ic.tax_ctx(src.id))
        copy.bill_to_tax_no_enc = svc.crypto.encrypt(tax, context=ic.tax_ctx(copy.id))
    for i in await ic.items_of(session, src.id):
        session.add(InvoiceItem(invoice_id=copy.id, position=i.position, description=i.description, hs_code=i.hs_code,
                                quantity=i.quantity, unit=i.unit, unit_price=i.unit_price, amount=i.amount))  # fmt: skip
    await session.flush()
    await ic.add_event(session, copy, "created", member.user_id, copied_from=src.id)
    return await ic.view(session, svc.crypto, copy, ic.ISSUER, member.role)


async def delete_draft(session: AsyncSession, member: Member, invoice_id: str) -> None:
    require_writer(member)
    inv, side = await ic.load(session, invoice_id, member.company_id, lock=True)
    if side != ic.ISSUER:
        raise ob.forbidden()
    if inv.status != "draft":
        raise ic.locked("Only a draft can be deleted.")
    await session.delete(inv)
    await session.flush()


# ------------------------------------------------------------------ links to orders (events from Module 4)
async def order_paid(session: AsyncSession, order_id: str) -> int:
    """All payments of the order are confirmed: the latest open commercial invoice (else proforma) becomes paid."""
    rows = (
        await session.execute(
            select(Invoice)
            .where(Invoice.order_id == order_id, Invoice.status.in_(ic.LIVE), Invoice.doc_type != "credit_note")
            .order_by(Invoice.doc_type.asc(), Invoice.created_at.desc())
            .with_for_update()
        )
    ).scalars().all()  # fmt: skip
    commercial = [i for i in rows if i.doc_type == "commercial"]
    target = commercial[0] if commercial else next(iter(rows), None)
    if target is None:
        return 0
    await _set_paid(session, target, None, "Order payments confirmed")
    return 1


async def order_cancelled(session: AsyncSession, order_id: str) -> int:
    """Drafts of a cancelled order disappear; sent invoices are voided with the reason shown to the buyer."""
    await session.execute(delete(Invoice).where(Invoice.order_id == order_id, Invoice.status == "draft"))
    rows = (
        await session.execute(
            select(Invoice).where(Invoice.order_id == order_id, Invoice.status.in_(ic.LIVE)).with_for_update()
        )
    ).scalars().all()  # fmt: skip
    for inv in rows:
        await _void(session, inv, None, "order cancelled")
    return len(rows)


def money_text(value: Decimal) -> str:
    return format(value, "f")

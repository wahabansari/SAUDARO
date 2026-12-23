"""Invoices, part 1: finding them, drafting them and showing them (docs/backend-module5.md sections 4, 5.1, 6.1).

An invoice is a document under the seller's own name. Nothing here touches money in or out of the platform.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import invoice_calc as calc
from saudaro_api import order_base as ob
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m5 import Invoice, InvoiceEvent, InvoiceItem, InvoiceSettings
from saudaro_api.models_orders import Order
from saudaro_api.money import CURRENCIES, decimals, quantize
from saudaro_api.rfq_core import field_errors, not_found, uuid_or_404
from saudaro_api.schemas_m5 import InvoiceCreateIn, InvoiceFields, InvoicePatchIn, ItemIn
from saudaro_api.security import FieldCrypto

WRITE_ROLES = ("owner", "admin", "sales")
ADMIN_ROLES = ("owner", "admin")
ISSUER, CLIENT = "issuer", "client"
LIVE = ("sent", "viewed", "accepted", "overdue", "expired")
SENT_STATES = (*LIVE, "paid")
VALID_UNTIL_MAX_DAYS = 90
DUE_MAX_DAYS = 365


def locked(message: str = "A sent invoice cannot be changed. Void it or issue a credit note.") -> AppError:
    return AppError("INVOICE_LOCKED", message, 409)


def today() -> date:
    return datetime.now(UTC).date()


def tax_ctx(invoice_id: str) -> str:
    return f"invoice:{invoice_id}:bill_to_tax_no"


def _err(field: str, message: str) -> AppError:
    return field_errors([{"field": field, "message": message}])


# ------------------------------------------------------------------ loading
async def load(session: AsyncSession, invoice_id: str, company_id: str, *, lock: bool = False) -> tuple[Invoice, str]:
    """The invoice and my side of it. Drafts are the issuer's only; anyone else gets the same NOT_FOUND."""
    iid = uuid_or_404(invoice_id)
    stmt = select(Invoice).where(Invoice.id == iid)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    inv = (await session.execute(stmt)).scalar_one_or_none()
    if inv is None:
        raise not_found()
    if inv.company_id == company_id:
        return inv, ISSUER
    if inv.client_company_id == company_id and inv.status != "draft":
        return inv, CLIENT
    raise not_found()


async def items_of(session: AsyncSession, invoice_id: str) -> list[InvoiceItem]:
    rows = await session.execute(
        select(InvoiceItem)
        .where(InvoiceItem.invoice_id == invoice_id)
        .order_by(InvoiceItem.position)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars())


async def add_event(session: AsyncSession, inv: Invoice, kind: str, user_id: str | None = None, **meta: Any) -> None:
    session.add(
        InvoiceEvent(invoice_id=inv.id, kind=kind, actor_user_id=user_id, meta={k: str(v) for k, v in meta.items()})
    )
    await session.flush()


# ------------------------------------------------------------------ parsing
def parse_decimal(
    value: str | None, field: str, *, places: int, allow_zero: bool, default: Decimal | None = None
) -> Decimal:
    if value is None or value == "":
        if default is not None:
            return default
        raise _err(field, "Enter a number.")
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise _err(field, "Enter a valid number.") from None
    if not number.is_finite() or number < 0 or (number == 0 and not allow_zero):
        raise _err(field, "The number must be above 0." if not allow_zero else "The number cannot be negative.")
    if number != number.quantize(Decimal(1).scaleb(-places)):
        raise _err(field, f"Use at most {places} decimal places.")
    if number >= Decimal("1e12"):
        raise _err(field, "That number is too large.")
    return number


def lines_of(items: Sequence[ItemIn]) -> list[calc.Line]:
    if not items:
        raise _err("items", "Add at least one item.")
    out: list[calc.Line] = []
    for n, item in enumerate(items):
        out.append(
            calc.Line(
                item.description,
                parse_decimal(item.quantity, f"items.{n}.quantity", places=4, allow_zero=False),
                item.unit,
                parse_decimal(item.unit_price, f"items.{n}.unit_price", places=4, allow_zero=False),
                item.hs_code,
            )
        )
    return out


def totals_for(
    lines: list[calc.Line], currency: str, incoterm: str | None, freight: str | None, insurance: str | None,
    discount: str | None,
) -> calc.Totals:  # fmt: skip
    if currency not in CURRENCIES:
        raise _err("currency", "Choose a supported currency.")
    if incoterm is not None and incoterm not in calc.INCOTERMS:
        raise _err("incoterm", "Choose a valid Incoterm.")
    places = decimals(currency)
    zero = Decimal(0)
    totals = calc.calculate(
        lines,
        currency=currency,
        incoterm=incoterm,
        freight=parse_decimal(freight, "freight", places=places, allow_zero=True, default=zero),
        insurance=parse_decimal(insurance, "insurance", places=places, allow_zero=True, default=zero),
        discount=parse_decimal(discount, "discount", places=places, allow_zero=True, default=zero),
    )
    if totals.discount > totals.subtotal:
        raise _err("discount", "The discount cannot be more than the subtotal.")
    return totals


# ------------------------------------------------------------------ orders
async def order_for(session: AsyncSession, member: Member, body: InvoiceCreateIn) -> Order:
    """The seller's order behind a proforma or commercial invoice (from `order_id` or an accepted quotation)."""
    order_id = body.order_id
    if order_id is None and body.quote_id is not None:
        from saudaro_api.models_chat import Deal

        order_id = (
            await session.execute(
                select(Order.id)
                .join(Deal, Deal.id == Order.deal_id)
                .where(Deal.quotation_id == uuid_or_404(body.quote_id), Order.seller_company_id == member.company_id)
            )
        ).scalar_one_or_none()
        if order_id is None:
            raise AppError("ORDER_NOT_INVOICEABLE", "This quotation has no order yet.", 409)
    if order_id is None:
        raise _err("order_id", "Choose the order this invoice is for.")
    order, side = await ob.load_order(session, order_id, member.company_id)
    if side != ob.SELLER:
        raise ob.forbidden("Only the seller of an order can invoice it.")
    if order.status == "cancelled":
        raise AppError("ORDER_NOT_INVOICEABLE", "This order was cancelled.", 409)
    return order


def check_items_in_order(items: Sequence[ItemIn] | None, order: Order | None, member: Member) -> None:
    """Sales staff bill only what the order says; owners and admins may add other lines."""
    if not items or order is None or member.role in ADMIN_ROLES:
        return
    for n, item in enumerate(items):
        if item.description.strip().lower() != order.product_title.strip().lower():
            raise AppError(
                "ITEM_NOT_IN_ORDER", "This item is not part of the order. Ask an owner or admin.", 422,
                extra={"field_errors": [{"field": f"items.{n}.description", "message": "Not in the order."}]},
            )  # fmt: skip


async def settings_of(session: AsyncSession, company_id: str) -> InvoiceSettings | None:
    return (
        await session.execute(select(InvoiceSettings).where(InvoiceSettings.company_id == company_id))
    ).scalar_one_or_none()


async def buyer_billing(session: AsyncSession, order: Order) -> tuple[str, str]:
    company = (await session.execute(select(Company).where(Company.id == order.buyer_company_id))).scalar_one()
    parts = [p for p in (company.address, company.city, company.country) if p]
    return company.legal_name, ", ".join(parts)


# ------------------------------------------------------------------ create and edit
def _check_dates(inv: Invoice) -> None:
    if inv.doc_type == "proforma":
        inv.due_date = None
        if inv.valid_until is not None and not 0 <= (inv.valid_until - inv.issue_date).days <= VALID_UNTIL_MAX_DAYS:
            raise _err("valid_until", "The offer can stay valid for up to 90 days after the issue date.")
    elif inv.doc_type == "commercial":
        inv.valid_until = None
        if inv.due_date is not None and not 0 <= (inv.due_date - inv.issue_date).days <= DUE_MAX_DAYS:
            raise _err("due_date", "The due date must be within 365 days of the issue date.")
    else:
        inv.valid_until = inv.due_date = None


async def apply_fields(
    session: AsyncSession, crypto: FieldCrypto, member: Member, inv: Invoice, body: InvoiceFields,
    order: Order | None,
) -> None:  # fmt: skip
    """Writes the editable fields and, when items came with the request, replaces them and recomputes the totals."""
    sent = body.model_fields_set
    for name in (
        "issue_date", "valid_until", "due_date", "incoterm", "incoterm_place", "payment_terms_code",
        "port_of_loading", "lead_time_days", "bill_to_name", "bill_to_address", "terms_text", "message_text",
        "template", "accent_color", "show_qr", "show_signature", "signatory_name", "remind_before_days",
        "total_differs_reason",
    ):  # fmt: skip
        if name in sent:
            value = getattr(body, name)
            if value is not None or name in ("valid_until", "due_date", "remind_before_days", "accent_color"):
                setattr(inv, name, value)
    if "ack_total_differs" in sent:
        if body.ack_total_differs and not body.total_differs_reason:
            raise _err("total_differs_reason", "Give a reason of 5 to 300 characters.")
        if not body.ack_total_differs:
            inv.total_differs_reason = None
    if "bill_to_tax_no" in sent:
        tax = body.bill_to_tax_no
        inv.bill_to_tax_no_enc = crypto.encrypt(tax, context=tax_ctx(inv.id)) if tax else None
    _check_dates(inv)
    existing = await items_of(session, inv.id)
    if body.items is not None:
        check_items_in_order(body.items, order, member)
        lines = lines_of(body.items)
    else:
        lines = [calc.Line(i.description, i.quantity, i.unit, i.unit_price, i.hs_code) for i in existing]
    if not lines:
        return
    currency = inv.currency
    totals = totals_for(
        lines, currency, inv.incoterm,
        body.freight if "freight" in sent else str(inv.freight),
        body.insurance if "insurance" in sent else str(inv.insurance),
        body.discount if "discount" in sent else str(inv.discount),
    )  # fmt: skip
    if body.items is not None:
        for row in existing:
            await session.delete(row)
        await session.flush()
        for n, (line, amount) in enumerate(zip(lines, totals.amounts, strict=True), start=1):
            session.add(
                InvoiceItem(
                    invoice_id=inv.id,
                    position=n,
                    description=line.description,
                    hs_code=line.hs_code,
                    quantity=line.quantity,
                    unit=line.unit,
                    unit_price=line.unit_price,
                    amount=amount,
                )
            )
    inv.freight, inv.insurance, inv.discount = totals.freight, totals.insurance, totals.discount
    inv.subtotal, inv.total, inv.total_words = totals.subtotal, totals.total, totals.words
    await session.flush()


async def create_draft(
    session: AsyncSession, crypto: FieldCrypto, member: Member, body: InvoiceCreateIn
) -> Invoice:  # fmt: skip
    if body.doc_type == "credit_note":
        raise _err("doc_type", "Create a credit note from the invoice it corrects.")
    order = await order_for(session, member, body)
    currency = body.currency or order.currency
    if currency != order.currency:
        raise AppError("CURRENCY_MISMATCH", "The invoice must use the order's currency.", 422)
    buyer_name, buyer_address = await buyer_billing(session, order)
    cfg = await settings_of(session, member.company_id)
    issue = body.issue_date or today()
    inv = Invoice(
        company_id=member.company_id, client_company_id=order.buyer_company_id, order_id=order.id,
        doc_type=body.doc_type, currency=currency, issue_date=issue, incoterm=order.incoterm,
        incoterm_place=order.load_port, payment_terms_code=order.payment_terms_text or order.payment_terms,
        port_of_loading=order.load_port, lead_time_days=order.lead_time_days,
        bill_to_name=buyer_name, bill_to_address=buyer_address or buyer_name,
        template=cfg.default_template if cfg else "classic", accent_color=cfg.accent_color if cfg else None,
        show_qr=cfg.show_qr if cfg else True, show_signature=cfg.show_signature if cfg else False,
        signatory_name=cfg.signatory_name if cfg else None,
        terms_text=cfg.default_terms if cfg else None, message_text=cfg.default_message if cfg else None,
        created_by=member.user_id,
    )  # fmt: skip
    if body.doc_type == "proforma":
        inv.valid_until = issue + timedelta(days=30)
    else:
        inv.due_date = issue + timedelta(days=cfg.default_due_days if cfg else 30)
    session.add(inv)
    await session.flush()
    fields = body.model_copy(update={"items": body.items or [_order_line(order)]})
    fields.model_fields_set.add("items")
    await apply_fields(session, crypto, member, inv, fields, order)
    await add_event(session, inv, "created", member.user_id)
    return inv


def _order_line(order: Order) -> ItemIn:
    return ItemIn(
        description=order.product_title, hs_code=order.hs_code if order.hs_code and order.hs_code.isdigit() else None,
        quantity=format(order.quantity.normalize(), "f"), unit=order.unit, unit_price=format(order.unit_price, "f"),
    )  # fmt: skip


async def patch_draft(
    session: AsyncSession, crypto: FieldCrypto, member: Member, inv: Invoice, body: InvoicePatchIn
) -> Invoice:  # fmt: skip
    if inv.status != "draft":
        raise locked()
    if inv.version != body.version:
        raise AppError("VERSION_CONFLICT", "Someone else changed this draft. Reload it.", 409,
                       extra={"version": inv.version})  # fmt: skip
    order = (await session.execute(select(Order).where(Order.id == inv.order_id))).scalar_one_or_none()
    await apply_fields(session, crypto, member, inv, body, order)
    inv.version += 1
    inv.updated_at = datetime.now(UTC)
    await session.flush()
    return inv


# ------------------------------------------------------------------ output
def allowed_actions(inv: Invoice, side: str, role: str) -> list[str]:
    out: list[str] = []
    writer = role in WRITE_ROLES
    admin = role in ADMIN_ROLES
    if side == ISSUER:
        if inv.status == "draft":
            if writer:
                out += ["edit", "send", "delete"]
        else:
            if writer and inv.status in LIVE and inv.doc_type != "credit_note":
                out.append("resend")
            if writer and inv.doc_type != "credit_note":
                out.append("duplicate")
            if admin and inv.status in LIVE and inv.doc_type != "credit_note":
                out += ["credit_note"] if inv.status != "expired" else []
            if admin and inv.status in (*LIVE, "paid"):
                out.append("void")
            if writer and inv.status in LIVE and inv.doc_type == "commercial":
                out.append("mark_paid")
        out.append("preview" if inv.status == "draft" else "download")
    elif inv.status in ("sent", "viewed") and inv.doc_type == "proforma" and role in WRITE_ROLES:
        out += ["accept", "download"]
    else:
        out.append("download")
    return out


def _s(value: Any) -> Any:
    return None if value is None else (str(value) if isinstance(value, Decimal | date | datetime) else value)


async def view(
    session: AsyncSession, crypto: FieldCrypto, inv: Invoice, side: str, role: str, *, detail: bool = True
) -> dict[str, Any]:  # fmt: skip
    out: dict[str, Any] = {
        "id": inv.id, "doc_type": inv.doc_type, "number": inv.number, "status": inv.status, "currency": inv.currency,
        "issue_date": inv.issue_date, "valid_until": inv.valid_until, "due_date": inv.due_date,
        "total": quantize(inv.total, inv.currency), "order_id": inv.order_id,
        "client_company_id": inv.client_company_id if side == ISSUER else None, "bill_to_name": inv.bill_to_name,
        "parent_invoice_id": inv.parent_invoice_id, "sent_at": inv.sent_at, "paid_at": inv.paid_at,
        "version": inv.version, "side": side, "allowed_actions": allowed_actions(inv, side, role),
        "created_at": inv.created_at,
    }  # fmt: skip
    out["total"] = _s(out["total"])
    if not detail:
        return out
    items = await items_of(session, inv.id)
    tax = crypto.decrypt(inv.bill_to_tax_no_enc, context=tax_ctx(inv.id)) if inv.bill_to_tax_no_enc else None
    out |= {
        "incoterm": inv.incoterm, "incoterm_place": inv.incoterm_place, "payment_terms_code": inv.payment_terms_code,
        "port_of_loading": inv.port_of_loading, "lead_time_days": inv.lead_time_days,
        "bill_to_address": inv.bill_to_address, "bill_to_tax_no": tax,
        "freight": _s(inv.freight), "insurance": _s(inv.insurance), "discount": _s(inv.discount),
        "subtotal": _s(inv.subtotal), "total_words": inv.total_words, "terms_text": inv.terms_text,
        "message_text": inv.message_text, "template": inv.template, "accent_color": inv.accent_color,
        "show_qr": inv.show_qr, "show_signature": inv.show_signature, "signatory_name": inv.signatory_name,
        "credit_reason": inv.credit_reason, "total_differs_reason": inv.total_differs_reason,
        "remind_before_days": inv.remind_before_days, "first_viewed_at": inv.first_viewed_at,
        "accepted_at": inv.accepted_at, "paid_note": inv.paid_note, "void_reason": inv.void_reason,
        "void_at": inv.void_at, "has_pdf": inv.pdf_path is not None, "pdf_sha256": inv.pdf_sha256,
        "freight_allowed": calc.freight_rules(inv.incoterm)[0], "insurance_allowed": calc.freight_rules(inv.incoterm)[1],
        "items": [
            {"position": i.position, "description": i.description, "hs_code": i.hs_code, "quantity": _s(i.quantity),
             "unit": i.unit, "unit_price": _s(i.unit_price), "amount": _s(i.amount)}
            for i in items
        ],
    }  # fmt: skip
    return out


async def credit_notes_total(session: AsyncSession, parent_id: str) -> Decimal:
    return Decimal(
        (
            await session.execute(
                select(func.coalesce(func.sum(Invoice.total), 0)).where(
                    Invoice.parent_invoice_id == parent_id, Invoice.doc_type == "credit_note", Invoice.status != "void"
                )
            )
        ).scalar_one()
    )

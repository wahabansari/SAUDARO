"""Order documents (doc 5.5): slots by rule, versions, acceptance and issue checks. No OCR: the uploader types
the key fields and the service compares them across documents and with the order."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import order_base as ob
from saudaro_api import payment_core as pc
from saudaro_api.deps import Member
from saudaro_api.errors import AppError
from saudaro_api.models_orders import Order, OrderDocument, OrderDocumentFile, OrderDocumentIssue
from saudaro_api.names import normalise, similarity

MAX_VERSIONS = 10
MAX_FILES_PER_ORDER = 300
QTY_TOLERANCE = Decimal("0.005")
C_D_TERMS = {"CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"}

# code, phase, provider, uploader, needs_acceptance
SLOTS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("proforma_invoice", "before_shipping", "seller", "seller", True),
    ("purchase_contract", "before_shipping", "both", "either", True),
    ("letter_of_credit", "before_shipping", "buyer_bank", "buyer", False),
    ("pre_shipment_inspection", "before_shipping", "inspector", "either", False),
    ("commercial_invoice", "at_shipping", "seller", "seller", False),
    ("packing_list", "at_shipping", "seller", "seller", False),
    ("bill_of_lading", "at_shipping", "shipping_line", "seller", False),
    ("certificate_of_origin", "at_shipping", "chamber_of_commerce", "seller", False),
    ("phytosanitary_certificate", "at_shipping", "plant_protection", "seller", False),
    ("delivery_order", "at_arrival", "shipping_line", "either", False),
    ("import_customs_declaration", "at_arrival", "buyer_agent", "buyer", False),
    ("halal_certificate", "at_shipping", "certifier", "seller", False),
)
CODES = tuple(s[0] for s in SLOTS)
# Compared with the buyer's legal name.
CONSIGNEE_DOCS = ("packing_list", "commercial_invoice", "bill_of_lading", "letter_of_credit")


def _now() -> datetime:
    return datetime.now(UTC)


async def create_slots(
    session: AsyncSession,
    order: Order,
    *,
    needs_phyto: bool,
    halal: bool,
) -> None:
    ship_by = order.ship_by or _now() + timedelta(days=30)
    base = order.created_at if order.created_at else _now()
    required = {
        "letter_of_credit": order.payment_method == "lc",
        "pre_shipment_inspection": order.inspection_agreed,
        "bill_of_lading": order.sea_freight,
        "phytosanitary_certificate": needs_phyto,
        "delivery_order": order.incoterm in C_D_TERMS,
        "halal_certificate": halal,
    }
    due = {
        "proforma_invoice": base + timedelta(days=3),
        "purchase_contract": base + timedelta(days=3),
        "letter_of_credit": base + timedelta(days=14),
        "pre_shipment_inspection": ship_by - timedelta(days=3),
    }
    for code, phase, provider, uploader, accept in SLOTS:
        if code == "halal_certificate" and not halal:
            continue  # the optional slot exists only for halal products
        session.add(
            OrderDocument(
                order_id=order.id,
                code=code,
                phase=phase,
                provider=provider,
                uploader=uploader,
                required=required.get(code, True),
                status="waiting" if phase == "at_arrival" else "needed",
                due_at=due.get(code, ship_by if phase == "at_shipping" else None),
                needs_acceptance=accept,
            )
        )
    await session.flush()
    for code in ("proforma_invoice", "purchase_contract"):
        slot = await slot_of(session, order.id, code)
        await ob.open_task(
            session,
            order,
            ob.SELLER if code == "proforma_invoice" else ob.BUYER,
            "upload_document",
            f"task.upload.{code}",
            ref_id=slot.id,
            due_at=slot.due_at,
        )


async def slot_of(session: AsyncSession, order_id: str, code: str) -> OrderDocument:
    if code not in CODES:
        raise ob.not_found()
    row = (
        await session.execute(
            select(OrderDocument)
            .where(OrderDocument.order_id == order_id, OrderDocument.code == code)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if row is None:
        raise ob.not_found()
    return row


def side_allowed(slot: OrderDocument, side: str) -> bool:
    return slot.uploader == "either" or slot.uploader == side


async def wake_arrival_slots(session: AsyncSession, order: Order) -> None:
    """After the goods sail, the arrival documents stop waiting."""
    rows = (
        await session.execute(
            select(OrderDocument).where(OrderDocument.order_id == order.id, OrderDocument.status == "waiting")
        )
    ).scalars()
    for slot in rows:
        slot.status = "needed"
        slot.due_at = (order.delivered_at or _now()) + timedelta(days=7)
    await session.flush()


async def current_file(session: AsyncSession, slot: OrderDocument) -> OrderDocumentFile | None:
    if slot.current_file_id is None:
        return None
    return (
        await session.execute(select(OrderDocumentFile).where(OrderDocumentFile.id == slot.current_file_id))
    ).scalar_one_or_none()


async def add_file(
    session: AsyncSession,
    order: Order,
    side: str,
    member: Member,
    slot: OrderDocument,
    staged: Any,
    *,
    is_draft: bool,
    issue_date: date | None,
    reference_no: str | None,
    parties: dict[str, str] | None,
    hs_code: str | None,
    quantity: Decimal | None,
    unit: str | None,
    ack_issues: bool,
) -> tuple[OrderDocumentFile, list[OrderDocumentIssue]]:
    if order.status == "cancelled":
        raise ob.bad_state("This order was cancelled.")
    if not side_allowed(slot, side):
        raise AppError("DOC_SIDE_NOT_ALLOWED", "Your side cannot upload this document.", 403)
    count = (await session.execute(select(func.count()).where(OrderDocumentFile.document_id == slot.id))).scalar_one()
    if count >= MAX_VERSIONS:
        raise ob.conflict("DOC_VERSION_LIMIT", "A document can have 10 versions at most.")
    total = (await session.execute(select(func.count()).where(OrderDocumentFile.order_id == order.id))).scalar_one()
    if total >= MAX_FILES_PER_ORDER:
        raise ob.conflict("DOC_LIMIT", "An order can hold 300 files.")
    row = OrderDocumentFile(
        document_id=slot.id,
        order_id=order.id,
        version=count + 1,
        file_key=staged.key,
        file_sha256=staged.sha256,
        size=staged.size,
        mime=staged.mime,
        file_name=staged.name,
        issue_date=issue_date,
        reference_no=reference_no,
        parties=parties,
        hs_code=hs_code,
        quantity=quantity,
        unit=unit,
        is_draft=is_draft,
        uploaded_by=member.user_id,
        uploaded_side=side,
    )
    session.add(row)
    await session.flush()
    slot.current_file_id = row.id
    slot.status = "draft" if is_draft else "done"
    await session.flush()
    issues = await run_checks(session, order)
    open_names = [i for i in issues if i.rule == "name_mismatch" and i.status == "open"]
    if slot.code == "bill_of_lading" and not is_draft and open_names and not ack_issues:
        raise ob.conflict("ISSUES_OPEN", "Names on your documents do not match. Check them, or confirm to continue.")
    if slot.code == "bill_of_lading" and not is_draft and open_names and ack_issues:
        for i in open_names:
            i.status, i.acknowledged_by = "acknowledged", member.user_id
    await ob.close_tasks(session, order.id, "upload_document", ref_id=slot.id)
    if slot.code == "packing_list" and is_draft:
        await ob.open_task(session, order, ob.BUYER, "review_packing_list", "task.review_packing_list", ref_id=slot.id)
    elif slot.code == "packing_list":
        await ob.close_tasks(session, order.id, "review_packing_list", ref_id=slot.id)
    await ob.log(session, order, "document.uploaded", side=side, user_id=member.user_id,
                 data={"code": slot.code, "version": row.version, "draft": is_draft})  # fmt: skip
    await ob.tell(session, order, ob.other(side), "order.document", actor_side=side, extra={"code": slot.code})
    if any(i.status == "open" for i in issues):
        await ob.tell(session, order, None, "order.issue", extra={"code": slot.code})
    if slot.code == "bill_of_lading" and not is_draft:
        await pc.evaluate_unlocks(session, order)  # a payment "against documents" opens with the final bill of lading
    await ob.emit(session, order, "document.updated", document_id=slot.id)
    return row, [i for i in issues if i.status == "open"]


async def accept(
    session: AsyncSession, order: Order, side: str, member: Member, slot: OrderDocument
) -> OrderDocumentFile:
    if not slot.needs_acceptance:
        raise ob.bad_state("This document does not need acceptance.")
    file = await current_file(session, slot)
    if file is None or file.is_draft:
        raise ob.bad_state("There is no final file to accept yet.")
    stamp = _now()
    if side == ob.BUYER:
        file.signed_by_buyer_at = file.signed_by_buyer_at or stamp
    else:
        file.signed_by_seller_at = file.signed_by_seller_at or stamp
    await session.flush()
    await ob.log(session, order, "document.accepted", side=side, user_id=member.user_id,
                 data={"code": slot.code, "version": file.version, "sha256": file.file_sha256})  # fmt: skip
    await ob.emit(session, order, "document.updated", document_id=slot.id)
    return file


# ------------------------------------------------------------------ issue checks
async def _latest_files(session: AsyncSession, order_id: str) -> dict[str, tuple[OrderDocument, OrderDocumentFile]]:
    rows = (
        await session.execute(
            select(OrderDocument, OrderDocumentFile)
            .join(OrderDocumentFile, OrderDocument.current_file_id == OrderDocumentFile.id)
            .where(OrderDocument.order_id == order_id)
        )
    ).all()
    return {d.code: (d, f) for d, f in rows}


async def run_checks(session: AsyncSession, order: Order) -> list[OrderDocumentIssue]:
    """Compares the typed fields. Issues are warnings; they never block by themselves. Re-run after every upload."""
    from saudaro_api.models import Company

    buyer_name = (
        await session.execute(select(Company.legal_name).where(Company.id == order.buyer_company_id))
    ).scalar_one()
    files = await _latest_files(session, order.id)
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for code in CONSIGNEE_DOCS:
        if code not in files:
            continue
        doc, f = files[code]
        consignee = (f.parties or {}).get("consignee")
        if consignee and normalise(consignee) != normalise(buyer_name):
            found[(doc.id, "name_mismatch")] = {
                "code": code, "found": consignee, "expected": buyer_name, "similarity": similarity(consignee, buyer_name)
            }  # fmt: skip
    for code, (doc, f) in files.items():
        if f.hs_code and order.hs_code and f.hs_code.replace(".", "")[:6] != order.hs_code.replace(".", "")[:6]:
            found[(doc.id, "hs_mismatch")] = {"code": code, "found": f.hs_code, "expected": order.hs_code}
        if f.quantity is not None and abs(f.quantity - order.quantity) > order.quantity * QTY_TOLERANCE:
            found[(doc.id, "quantity_mismatch")] = {
                "code": code,
                "found": str(f.quantity),
                "expected": str(order.quantity),
            }
    bl = files.get("bill_of_lading")
    if bl and bl[1].issue_date:
        bl_date = bl[1].issue_date
        inv = files.get("commercial_invoice")
        insp = files.get("pre_shipment_inspection")
        if inv and inv[1].issue_date and inv[1].issue_date > bl_date:
            found[(inv[0].id, "date_order")] = {"code": "commercial_invoice", "later_than": "bill_of_lading"}
        if insp and insp[1].issue_date and insp[1].issue_date > bl_date:
            found[(insp[0].id, "date_order")] = {"code": "pre_shipment_inspection", "later_than": "bill_of_lading"}
        if bl_date > _now().date():
            found[(bl[0].id, "date_order")] = {"code": "bill_of_lading", "in_future": True}
    existing = list(
        (
            await session.execute(
                select(OrderDocumentIssue)
                .where(OrderDocumentIssue.order_id == order.id)
                .execution_options(populate_existing=True)
            )
        ).scalars()
    )
    by_key = {(i.document_id, i.rule): i for i in existing if i.status != "fixed"}
    for key, detail in found.items():
        if key in by_key:
            by_key[key].detail = detail
        else:
            row = OrderDocumentIssue(order_id=order.id, document_id=key[0], rule=key[1], detail=detail)
            session.add(row)
            by_key[key] = row
    for key, row in by_key.items():
        if key not in found:
            row.status = "fixed"  # a new version removed the difference
    await session.flush()
    return [r for r in by_key.values()]


# ------------------------------------------------------------------ views
def progress(slots: list[OrderDocument]) -> dict[str, int]:
    req = [s for s in slots if s.required]
    return {"done": sum(1 for s in req if s.status == "done"), "total": len(req)}


def customs_text(country: str | None) -> str:
    place = country or "the destination country"
    return (
        f"Check the import rules of {place} with your clearing agent. Names, HS code and quantity must match on the "
        "invoice, the packing list and the bill of lading."
    )


def slot_out(
    slot: OrderDocument, file: OrderDocumentFile | None, side: str, issues: list[OrderDocumentIssue]
) -> dict[str, Any]:
    soon = (
        slot.status == "needed"
        and slot.due_at is not None
        and slot.due_at - _now() <= timedelta(days=3)
        and slot.required
    )
    return {
        "id": slot.id, "code": slot.code, "phase": slot.phase, "provider": slot.provider, "uploader": slot.uploader,
        "required": slot.required, "status": "due_soon" if soon else slot.status, "due_at": slot.due_at,
        "needs_acceptance": slot.needs_acceptance, "can_upload": side_allowed(slot, side),
        "file": None if file is None else {
            "id": file.id, "version": file.version, "is_draft": file.is_draft, "file_name": file.file_name,
            "size": file.size, "mime": file.mime, "issue_date": file.issue_date, "reference_no": file.reference_no,
            "uploaded_side": file.uploaded_side, "created_at": file.created_at,
            "accepted_by_buyer": file.signed_by_buyer_at is not None,
            "accepted_by_seller": file.signed_by_seller_at is not None,
        },
        "issues": [
            {"id": i.id, "rule": i.rule, "status": i.status, "detail": i.detail} for i in issues if i.document_id == slot.id
        ],
    }  # fmt: skip

"""Order documents: slots, uploads with versions, acceptance, issue warnings, signed links and the ZIP (doc 6)."""

import asyncio
import csv
import io
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from zipstream import ZipStream  # type: ignore[import-untyped]

from saudaro_api import document_core as dc
from saudaro_api import order_base as ob
from saudaro_api import order_files, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_orders import OrderDocument, OrderDocumentFile, OrderDocumentIssue
from saudaro_api.schemas_orders import DocumentFileIn
from saudaro_api.storage import DEAL_BUCKET, Storage, StorageUnavailable

router = APIRouter(prefix="/v1", tags=["order-documents"])
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]
LINK_SECONDS = 60
ZIP_LIMIT = 500 * 1024 * 1024


@router.get("/orders/{order_id}/documents")
async def documents(order_id: str, member: AnyMember, session: DbSession) -> dict[str, Any]:
    order, side = await ob.load_order(session, order_id, member.company_id)
    slots = list(
        (await session.execute(select(OrderDocument).where(OrderDocument.order_id == order.id))).scalars().all()
    )
    order_index = {code: i for i, code in enumerate(dc.CODES)}
    slots.sort(key=lambda s: order_index.get(s.code, 99))
    files = {
        f.id: f
        for f in (
            await session.execute(select(OrderDocumentFile).where(OrderDocumentFile.order_id == order.id))
        ).scalars()
    }
    issues = list(
        (
            await session.execute(
                select(OrderDocumentIssue).where(
                    OrderDocumentIssue.order_id == order.id, OrderDocumentIssue.status != "fixed"
                )
            )
        )
        .scalars()
        .all()
    )
    country = (
        await session.execute(select(Company.country).where(Company.id == order.buyer_company_id))
    ).scalar_one_or_none()
    items = [dc.slot_out(s, files.get(s.current_file_id) if s.current_file_id else None, side, issues) for s in slots]
    return {
        "items": items,
        "progress": dc.progress(slots),
        "phases": ["before_shipping", "at_shipping", "at_arrival"],
        "customs_checklist": dc.customs_text(country),
        "my_side": side,
    }


@router.post("/orders/{order_id}/documents/{code}/files", status_code=201)
async def upload_file(
    order_id: str, code: str, body: DocumentFileIn, request: Request, member: AnyMember, session: DbSession, svc: Svc,
    key: IdemKey = None,
) -> dict[str, Any]:  # fmt: skip
    ob.require_writer(member)

    async def run() -> dict[str, Any]:
        await throttle_subject(svc, ratelimit.ORDER_UPLOADS, member.user_id)
        order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
        slot = await dc.slot_of(session, order.id, code)
        staged = order_files.read_token(svc, body.file_token, member.user_id, "document")
        quantity = money_decimal(body.quantity) if body.quantity else None
        row, open_issues = await dc.add_file(
            session, order, side, member, slot, staged, is_draft=body.is_draft, issue_date=body.issue_date,
            reference_no=body.reference_no, parties=body.parties, hs_code=body.hs_code, quantity=quantity,
            unit=body.unit, ack_issues=body.ack_issues,
        )  # fmt: skip
        await ob.audit(session, request, member, "document.uploaded", order_id=order.id, code=code, version=row.version)
        files = {row.id: row}
        out = dc.slot_out(slot, files[row.id], side, open_issues)
        return {**out, "warnings": [{"id": i.id, "rule": i.rule, "detail": i.detail} for i in open_issues]}

    return await ob.once(session, member, key, f"doc.upload:{order_id}:{code}", run)


def money_decimal(value: str) -> Any:
    from decimal import Decimal, InvalidOperation

    try:
        out = Decimal(value)
    except InvalidOperation:
        raise ob.field_errors([{"field": "quantity", "message": "Enter a valid number."}]) from None
    if out <= 0:
        raise ob.field_errors([{"field": "quantity", "message": "The quantity must be above 0."}])
    return out


@router.post("/order-documents/{document_id}/accept")
async def accept(document_id: str, request: Request, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_admin(member)
    did = ob.uuid_or_404(document_id)
    order_id = (
        await session.execute(select(OrderDocument.order_id).where(OrderDocument.id == did))
    ).scalar_one_or_none()
    if order_id is None:
        raise ob.not_found()
    order, side = await ob.load_order(session, order_id, member.company_id, lock=True)
    slot = (await session.execute(select(OrderDocument).where(OrderDocument.id == did).with_for_update())).scalar_one()
    file = await dc.accept(session, order, side, member, slot)
    await ob.audit(
        session, request, member, "document.accepted", order_id=order.id, code=slot.code, version=file.version
    )
    return dc.slot_out(slot, file, side, [])


@router.get("/order-document-files/{file_id}/link")
async def file_link(file_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc) -> dict[str, Any]:
    row = (
        await session.execute(select(OrderDocumentFile).where(OrderDocumentFile.id == ob.uuid_or_404(file_id)))
    ).scalar_one_or_none()
    if row is None:
        raise ob.not_found()
    order, _side = await ob.load_order(session, row.order_id, member.company_id)
    try:
        url = await svc.storage.signed_url(DEAL_BUCKET, row.file_key, LINK_SECONDS)
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    await ob.audit(session, request, member, "document.link_created", order_id=order.id)
    return {"url": url, "expires_in": LINK_SECONDS, "file_name": row.file_name}


@router.post("/order-document-issues/{issue_id}/acknowledge")
async def acknowledge_issue(issue_id: str, request: Request, member: AnyMember, session: DbSession) -> dict[str, Any]:
    ob.require_writer(member)
    issue = (
        await session.execute(
            select(OrderDocumentIssue).where(OrderDocumentIssue.id == ob.uuid_or_404(issue_id)).with_for_update()
        )
    ).scalar_one_or_none()
    if issue is None:
        raise ob.not_found()
    order, side = await ob.load_order(session, issue.order_id, member.company_id, lock=True)
    if issue.status == "open":
        issue.status, issue.acknowledged_by = "acknowledged", member.user_id
        await session.flush()
        await ob.log(
            session, order, "document.issue_acknowledged", side=side, user_id=member.user_id, data={"rule": issue.rule}
        )
        await ob.emit(session, order, "document.updated", document_id=issue.document_id)
    await ob.audit(session, request, member, "document.issue_acknowledged", order_id=order.id, rule=issue.rule)
    return {"id": issue.id, "rule": issue.rule, "status": issue.status}


def _zip_iter(
    storage: Storage, loop: asyncio.AbstractEventLoop, entries: list[tuple[str, str]], index: bytes
) -> Iterator[bytes]:
    """Runs in a worker thread: every file is fetched when the ZIP reaches it, so memory stays small."""

    def chunks(key: str) -> Iterator[bytes]:
        yield asyncio.run_coroutine_threadsafe(storage.get(DEAL_BUCKET, key), loop).result(timeout=60)

    zs = ZipStream()
    zs.add(index, "index.csv")
    for name, key in entries:
        zs.add(chunks(key), name)
    yield from zs


@router.get("/orders/{order_id}/documents.zip")
async def zip_all(
    order_id: str, request: Request, member: AnyMember, session: DbSession, svc: Svc
) -> StreamingResponse:
    await throttle_subject(svc, ratelimit.ZIP_DOWNLOAD, member.user_id)
    order, _side = await ob.load_order(session, order_id, member.company_id)
    rows = (
        await session.execute(
            select(OrderDocument, OrderDocumentFile)
            .join(OrderDocumentFile, OrderDocument.current_file_id == OrderDocumentFile.id)
            .where(OrderDocument.order_id == order.id)
            .order_by(OrderDocument.code)
        )
    ).all()
    if sum(f.size for _d, f in rows) > ZIP_LIMIT:
        raise ob.conflict("ZIP_TOO_LARGE", "These files are too large to download together. Download them one by one.")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["file", "document", "version", "draft", "issue_date", "reference", "sha256"])
    entries: list[tuple[str, str]] = []
    for doc, f in rows:
        ext = (f.file_name or "").rsplit(".", 1)[-1] if f.file_name and "." in f.file_name else "bin"
        name = f"{order.number}/{doc.phase}/{doc.code}-v{f.version}.{ext[:5]}"
        entries.append((name, f.file_key))
        writer.writerow(
            [name, doc.code, f.version, f.is_draft, f.issue_date or "", f.reference_no or "", f.file_sha256]
        )
    await ob.audit(session, request, member, "document.zip_downloaded", order_id=order.id, files=len(entries))
    iterator = _zip_iter(svc.storage, asyncio.get_running_loop(), entries, buf.getvalue().encode())
    return StreamingResponse(
        iterator,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{order.number}-documents.zip"',
            "Cache-Control": "no-store",
        },
    )

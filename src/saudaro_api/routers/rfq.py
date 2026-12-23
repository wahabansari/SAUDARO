"""Buyer side of Module 3, part 1: RFQ drafts, publish, edit, attachments, quotes and Q&A (doc section 6)."""

import contextlib
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from starlette.concurrency import run_in_threadpool

from saudaro_api import audit, media, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.deps import DbSession, Member, Svc, require_role
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m2 import Category, StoreProfile
from saudaro_api.models_m3 import (
    Quotation,
    Rfq,
    RfqAttachment,
    RfqInvite,
    RfqMatch,
    RfqQuestion,
)
from saudaro_api.notify import notify
from saudaro_api.rfq_core import (
    LIVE_QUOTE,
    MAX_ATTACHMENTS,
    MAX_INVITES,
    MAX_OPEN_RFQS,
    add_event,
    audit_as,
    category_ids,
    cert_ids,
    check_dates,
    field_errors,
    find_matches,
    invited_ids,
    is_new_company,
    missing_for_publish,
    new_link_token,
    not_found,
    own_rfq,
    quote_count,
    require_buyer_company,
    rfq_view,
    uuid_or_404,
)
from saudaro_api.schemas_m3 import (
    AnswerIn,
    CompareOut,
    CompareRow,
    ExtendIn,
    InviteIn,
    LinkOut,
    MatchCount,
    MatchPreviewIn,
    QuestionList,
    QuestionOut,
    QuoteList,
    QuoteSort,
    RfqCounts,
    RfqFields,
    RfqListStatus,
    RfqOut,
    RfqPage,
    RfqRow,
)
from saudaro_api.storage import DEAL_BUCKET, SIGNED_LINK_SECONDS, StorageUnavailable
from saudaro_api.tools_core import consume_prefill

router = APIRouter(prefix="/v1/rfqs", tags=["rfq"])

BuyerEditor = Annotated[Member, Depends(require_role("owner", "admin", "sales"))]
BuyerReader = Annotated[Member, Depends(require_role("owner", "admin", "sales", "viewer"))]
LOCKED_AFTER_QUOTE = {"quotes_due_at", "delivery_by", "specs"}
MATCHING_FIELDS = {"category", "visibility", "required_certs", "supplier_country", "min_supplier_years"}
MAX_COMPARE = 5


def storage_down() -> AppError:
    return AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503)


# ------------------------------------------------------------------ helpers
async def _column_values(
    svc: Svc, session: DbSession, body: RfqFields, *, only: set[str] | None = None
) -> dict[str, Any]:
    """Turns the request into table columns: slugs become ids, the tax number is encrypted, nothing else is trusted."""
    values: dict[str, Any] = {}
    sent = body.model_fields_set if only is None else body.model_fields_set & only
    for name in sent:
        value = getattr(body, name)
        if name == "category":
            if value is None:
                values["category_id"] = None
            else:
                found = await category_ids(session, value)
                if found is None:
                    raise field_errors([{"field": "category", "message": "Choose a valid category."}])
                values["category_id"] = found[0]
        elif name == "required_certs":
            values["required_cert_ids"] = await cert_ids(session, value or [])
        elif name == "tax_no":
            values["tax_no_enc"] = svc.crypto.encrypt(value, context="rfqs.tax_no") if value else None
        elif name == "packaging":
            values["packaging"] = value or []
        elif name == "invoice_prefs":
            values["invoice_prefs"] = value or {}
        else:
            values[name] = value
    return values


async def _rematch(session: DbSession, rfq: Rfq, actor_company: str) -> int:
    """Runs the matcher and adds stores that are new. Stores already matched stay matched."""
    cat = None
    if rfq.category_id:
        slug = (await session.execute(select(Category.slug).where(Category.id == rfq.category_id))).scalar_one()
        found = await category_ids(session, slug)
        cat = found[1] if found else None
    matches = await find_matches(
        session,
        buyer_company_id=rfq.buyer_company_id,
        category_slug_ids=cat,
        visibility=rfq.visibility,
        cert_id_list=list(rfq.required_cert_ids or []),
        country=rfq.supplier_country,
        years=rfq.min_supplier_years,
        invited=await invited_ids(session, rfq.id),
    )
    added: list[str] = []
    for company_id, score in matches:
        row = (
            await session.execute(
                pg_insert(RfqMatch)
                .values(rfq_id=rfq.id, store_company_id=company_id, score=score)
                .on_conflict_do_nothing()
                .returning(RfqMatch.store_company_id)
            )
        ).first()
        if row:
            added.append(company_id)
    if added:
        await notify(session, added, "rfq.matched", {"rfq_id": rfq.id})
    return len(added)


async def _quoting_companies(session: DbSession, rfq_id: str) -> list[str]:
    return list(
        (
            await session.execute(
                select(Quotation.seller_company_id).where(Quotation.rfq_id == rfq_id, Quotation.status.in_(LIVE_QUOTE))
            )
        ).scalars()
    )


# ------------------------------------------------------------------ drafts and reads
@router.post("", response_model=RfqOut, status_code=201)
async def create_draft(
    body: RfqFields,
    member: BuyerEditor,
    svc: Svc,
    session: DbSession,
    prefill_token: Annotated[str | None, Query(min_length=22, max_length=22, pattern=r"^[A-Za-z0-9_-]+$")] = None,
) -> RfqOut:
    await require_buyer_company(session, member)
    limit = ratelimit.RFQ_CREATE_NEW if await is_new_company(session, member.company_id) else ratelimit.RFQ_CREATE
    await throttle_subject(svc, limit, member.company_id)
    values = await _column_values(svc, session, body)
    errors = (
        check_dates(body.quotes_due_at, body.delivery_by, published_at=None)
        if body.quotes_due_at or body.delivery_by
        else []
    )
    if errors:
        raise field_errors(errors)
    if prefill_token:  # the Module 6 calculator link: one use, inside this same transaction
        await consume_prefill(session, prefill_token)
    rfq = Rfq(buyer_company_id=member.company_id, created_by=member.user_id, status="draft", **values)
    session.add(rfq)
    await session.flush()
    await session.refresh(rfq)
    return await rfq_view(session, rfq)


@router.get("", response_model=RfqPage)
async def list_rfqs(
    member: BuyerReader,
    session: DbSession,
    status: RfqListStatus = "all",
    q: Annotated[str | None, Query(max_length=60)] = None,
) -> RfqPage:
    counts_rows = (
        await session.execute(
            select(Rfq.status, func.count()).where(Rfq.buyer_company_id == member.company_id).group_by(Rfq.status)
        )
    ).all()
    by = {s: n for s, n in counts_rows}
    received = (
        await session.execute(
            select(func.count(func.distinct(Quotation.rfq_id)))
            .join(Rfq, Rfq.id == Quotation.rfq_id)
            .where(Rfq.buyer_company_id == member.company_id, Rfq.status == "open", Quotation.status.in_(LIVE_QUOTE))
        )
    ).scalar_one()
    stmt = select(Rfq).where(Rfq.buyer_company_id == member.company_id)
    if status == "open":
        stmt = stmt.where(Rfq.status == "open")
    elif status == "draft":
        stmt = stmt.where(Rfq.status == "draft")
    elif status == "closed":
        stmt = stmt.where(Rfq.status.in_(("closed", "expired", "awarded", "cancelled")))
    elif status == "quotes_received":
        stmt = stmt.where(
            Rfq.id.in_(select(Quotation.rfq_id).where(Quotation.status.in_(LIVE_QUOTE))), Rfq.status == "open"
        )
    if q:
        stmt = stmt.where(Rfq.product_name.ilike(f"%{q[:60].replace('%', '').replace('_', '')}%"))
    rows = (await session.execute(stmt.order_by(Rfq.created_at.desc()).limit(50))).scalars().all()
    items = [
        RfqRow(
            id=r.id,
            number=r.number,
            status=r.status,
            product_name=r.product_name,
            quantity=r.quantity,
            unit=r.unit,
            quotes_due_at=r.quotes_due_at,
            quote_count=await quote_count(session, r.id),
            created_at=r.created_at,
        )
        for r in rows
    ]
    counts = RfqCounts(
        open=by.get("open", 0),
        quotes_received=received,
        awaiting_reply=received,
        draft=by.get("draft", 0),
        closed=sum(by.get(s, 0) for s in ("closed", "expired", "awarded", "cancelled")),
    )
    return RfqPage(items=items, counts=counts)


@router.post("/match-preview", response_model=MatchCount)
async def match_preview(body: MatchPreviewIn, member: BuyerEditor, svc: Svc, session: DbSession) -> MatchCount:
    """Only a count, never store names, so a buyer cannot read the seller list."""
    await throttle_subject(svc, ratelimit.MATCH_PREVIEW, member.user_id)
    if body.visibility == "private_link":
        return MatchCount(count=0)
    if body.visibility == "invited":
        return MatchCount(count=body.invited_count)
    cats = None
    if body.category:
        found = await category_ids(session, body.category)
        if found is None:
            raise field_errors([{"field": "category", "message": "Choose a valid category."}])
        cats = found[1]
    matches = await find_matches(
        session,
        buyer_company_id=member.company_id,
        category_slug_ids=cats,
        visibility=body.visibility,
        cert_id_list=await cert_ids(session, list(body.required_certs)),
        country=body.supplier_country,
        years=body.min_supplier_years,
        invited=[],
    )
    return MatchCount(count=len(matches))


@router.get("/{rfq_id}", response_model=RfqOut)
async def get_rfq(rfq_id: str, member: BuyerReader, session: DbSession) -> RfqOut:
    return await rfq_view(session, await own_rfq(session, member, rfq_id))


@router.patch("/{rfq_id}", response_model=RfqOut)
async def patch_rfq(rfq_id: str, body: RfqFields, member: BuyerEditor, svc: Svc, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status not in ("draft", "open"):
        raise AppError("RFQ_NOT_OPEN", "This RFQ can no longer be changed.", 409)
    sent = body.model_fields_set
    quoted = rfq.status == "open" and await quote_count(session, rfq.id) > 0
    if quoted and (locked := sorted(sent - LOCKED_AFTER_QUOTE)):
        raise AppError(
            "RFQ_LOCKED_FIELD",
            "These fields cannot change after quotations arrived.",
            409,
            extra={"fields": locked},
        )
    if (
        "billing_name" in sent or "tax_no" in sent or "billing_address" in sent or "invoice_currency" in sent
    ) and member.role not in (
        "owner",
        "admin",
    ):
        raise AppError("FORBIDDEN", "Only an owner or admin can change billing data.", 403)
    values = await _column_values(svc, session, body)
    due = body.quotes_due_at if "quotes_due_at" in sent else rfq.quotes_due_at
    delivery = body.delivery_by if "delivery_by" in sent else rfq.delivery_by
    if sent & {"quotes_due_at", "delivery_by"}:
        errors = check_dates(due, delivery, published_at=rfq.published_at)
        if errors:
            raise field_errors(errors)
    if values:
        await session.execute(update(Rfq).where(Rfq.id == rfq.id).values(**values, updated_at=func.now()))
        await session.refresh(rfq)
    if rfq.status == "open":
        if quoted:
            await add_event(session, rfq.id, "edited", member.company_id, {"fields": sorted(sent)})
            await notify(session, await _quoting_companies(session, rfq.id), "rfq.edited", {"rfq_id": rfq.id})
        if sent & MATCHING_FIELDS:
            await _rematch(session, rfq, member.company_id)
    return await rfq_view(session, rfq)


# ------------------------------------------------------------------ attachments
@router.post("/{rfq_id}/attachments", response_model=RfqOut, status_code=201)
async def add_attachment(
    rfq_id: str, file: Annotated[UploadFile, File()], member: BuyerEditor, svc: Svc, session: DbSession
) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status not in ("draft", "open"):
        raise AppError("RFQ_NOT_OPEN", "This RFQ can no longer be changed.", 409)
    count = (await session.execute(select(func.count()).where(RfqAttachment.rfq_id == rfq.id))).scalar_one()
    if count >= MAX_ATTACHMENTS:
        raise AppError("ATTACHMENT_LIMIT", "An RFQ can have 8 files at most.", 409)
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, member.user_id)
    data = await media.read_limited(file, media.LIMIT_ATTACHMENT)
    mime = await run_in_threadpool(media.check_attachment, data)
    path = media.new_object_path(member.company_id, mime)
    try:
        await svc.storage.put(DEAL_BUCKET, path, data, mime)
    except StorageUnavailable:
        raise storage_down() from None
    await session.execute(
        insert(RfqAttachment).values(
            rfq_id=rfq.id,
            file_path=path,
            name=media.display_name(file.filename),
            mime=mime,
            size_bytes=len(data),
            sha256=media.sha256(data),
        )
    )
    return await rfq_view(session, rfq)


@router.delete("/{rfq_id}/attachments/{attachment_id}", status_code=204)
async def remove_attachment(rfq_id: str, attachment_id: str, member: BuyerEditor, svc: Svc, session: DbSession) -> None:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    row = (
        await session.execute(
            select(RfqAttachment).where(RfqAttachment.id == uuid_or_404(attachment_id), RfqAttachment.rfq_id == rfq.id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    await session.execute(delete(RfqAttachment).where(RfqAttachment.id == row.id))
    with contextlib.suppress(StorageUnavailable):  # the nightly cleanup removes files that have no row
        await svc.storage.delete(DEAL_BUCKET, [row.file_path])


@router.get("/{rfq_id}/attachments/{attachment_id}/link", response_model=LinkOut)
async def attachment_link(
    rfq_id: str, attachment_id: str, request: Request, member: BuyerReader, svc: Svc, session: DbSession
) -> LinkOut:
    rfq = await own_rfq(session, member, rfq_id)
    row = (
        await session.execute(
            select(RfqAttachment).where(RfqAttachment.id == uuid_or_404(attachment_id), RfqAttachment.rfq_id == rfq.id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    try:
        url = await svc.storage.signed_url(DEAL_BUCKET, row.file_path, SIGNED_LINK_SECONDS)
    except StorageUnavailable:
        raise storage_down() from None
    await audit_as(session, request, member, audit.DOCUMENT_LINK_CREATED, {"rfq_id": rfq.id, "attachment_id": row.id})
    return LinkOut(url=url, expires_in=SIGNED_LINK_SECONDS)


# ------------------------------------------------------------------ state changes
@router.post("/{rfq_id}/invites", response_model=RfqOut)
async def invite_stores(rfq_id: str, body: InviteIn, member: BuyerEditor, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status not in ("draft", "open") or rfq.visibility != "invited":
        raise AppError("RFQ_NOT_OPEN", "Invitations need an open or draft RFQ with invited visibility.", 409)
    found = (
        (
            await session.execute(
                select(StoreProfile.company_id).where(
                    StoreProfile.slug.in_(body.store_slugs), StoreProfile.status == "published"
                )
            )
        )
        .scalars()
        .all()
    )
    if len(found) != len(set(body.store_slugs)):
        raise field_errors([{"field": "store_slugs", "message": "One of these stores cannot be invited."}])
    already = set(await invited_ids(session, rfq.id))
    fresh = [c for c in found if c not in already and c != member.company_id]
    if len(already) + len(fresh) > MAX_INVITES:
        raise field_errors([{"field": "store_slugs", "message": "You can invite 50 stores at most."}])
    for company_id in fresh:
        await session.execute(
            insert(RfqInvite).values(rfq_id=rfq.id, store_company_id=company_id, invited_by=member.user_id)
        )
    if rfq.status == "open" and fresh:
        for company_id in fresh:
            await session.execute(
                pg_insert(RfqMatch).values(rfq_id=rfq.id, store_company_id=company_id, score=0).on_conflict_do_nothing()
            )
        await notify(session, fresh, "rfq.invited", {"rfq_id": rfq.id})
    return await rfq_view(session, rfq)


@router.post("/{rfq_id}/publish", response_model=RfqOut)
async def publish(rfq_id: str, member: BuyerEditor, svc: Svc, request: Request, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status != "draft":
        raise AppError("RFQ_NOT_OPEN", "Only a draft can be published.", 409)
    await require_buyer_company(session, member)
    await throttle_subject(svc, ratelimit.RFQ_PUBLISH, member.company_id)
    errors = missing_for_publish(rfq, rfq.category_id is not None)
    if rfq.visibility == "invited" and not await invited_ids(session, rfq.id):
        errors.append({"field": "invites", "message": "Invite at least one store."})
    errors += check_dates(rfq.quotes_due_at, rfq.delivery_by, published_at=None)
    if errors:
        raise field_errors(errors, code="RFQ_INCOMPLETE")
    open_count = (
        await session.execute(
            select(func.count()).where(Rfq.buyer_company_id == member.company_id, Rfq.status == "open")
        )
    ).scalar_one()
    if open_count >= MAX_OPEN_RFQS:
        raise AppError("RFQ_LIMIT", "You can have 50 open RFQs at once.", 409)
    number = (await session.execute(text("SELECT app.next_rfq_number()"))).scalar_one()
    private_link = None
    link = rfq.link_hash
    if rfq.visibility == "private_link":
        private_link, link = new_link_token()
    await session.execute(
        update(Rfq)
        .where(Rfq.id == rfq.id)
        .values(number=number, status="open", published_at=func.now(), link_hash=link, updated_at=func.now())
    )
    await session.refresh(rfq)
    await add_event(session, rfq.id, "posted", member.company_id)
    matched = await _rematch(session, rfq, member.company_id)
    if matched:
        await add_event(session, rfq.id, "matched", member.company_id, {"stores": matched})
    await audit_as(session, request, member, "rfq.published", {"rfq_id": rfq.id, "number": number})
    return await rfq_view(session, rfq, private_link=private_link)


@router.post("/{rfq_id}/rotate-link", response_model=RfqOut)
async def rotate_link(rfq_id: str, member: BuyerEditor, session: DbSession) -> RfqOut:
    """A new private link; the old one stops working at once."""
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.visibility != "private_link" or rfq.status not in ("draft", "open"):
        raise AppError("RFQ_NOT_OPEN", "Only an open private-link RFQ has a link.", 409)
    token, hashed = new_link_token()
    await session.execute(update(Rfq).where(Rfq.id == rfq.id).values(link_hash=hashed, updated_at=func.now()))
    await session.refresh(rfq)
    return await rfq_view(session, rfq, private_link=token)


@router.post("/{rfq_id}/extend", response_model=RfqOut)
async def extend(rfq_id: str, body: ExtendIn, member: BuyerEditor, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status != "open" or rfq.quotes_due_at is None or rfq.published_at is None:
        raise AppError("RFQ_NOT_OPEN", "Only an open RFQ can be extended.", 409)
    if body.quotes_due_at <= rfq.quotes_due_at:
        raise field_errors([{"field": "quotes_due_at", "message": "Choose a date after the current deadline."}])
    errors = check_dates(body.quotes_due_at, rfq.delivery_by, published_at=rfq.published_at)
    if errors:
        raise field_errors(errors)
    await session.execute(
        update(Rfq).where(Rfq.id == rfq.id).values(quotes_due_at=body.quotes_due_at, updated_at=func.now())
    )
    await session.refresh(rfq)
    await add_event(session, rfq.id, "extended", member.company_id, {"quotes_due_at": body.quotes_due_at.isoformat()})
    await notify(session, await _quoting_companies(session, rfq.id), "rfq.extended", {"rfq_id": rfq.id})
    return await rfq_view(session, rfq)


@router.post("/{rfq_id}/close", response_model=RfqOut)
async def close(rfq_id: str, member: BuyerEditor, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    if rfq.status != "open":
        raise AppError("RFQ_NOT_OPEN", "Only an open RFQ can be closed.", 409)
    await session.execute(
        update(Rfq).where(Rfq.id == rfq.id).values(status="closed", closed_at=func.now(), updated_at=func.now())
    )
    await session.refresh(rfq)
    await add_event(session, rfq.id, "closed", member.company_id)
    await notify(session, await _quoting_companies(session, rfq.id), "rfq.closed", {"rfq_id": rfq.id})
    return await rfq_view(session, rfq)


@router.post("/{rfq_id}/cancel", response_model=RfqOut)
async def cancel(rfq_id: str, member: BuyerEditor, session: DbSession) -> RfqOut:
    rfq = await own_rfq(session, member, rfq_id, lock=True)
    any_quote = (await session.execute(select(func.count()).where(Quotation.rfq_id == rfq.id))).scalar_one() > 0
    if rfq.status not in ("draft", "open") or any_quote:
        raise AppError("RFQ_NOT_OPEN", "Only a draft, or an open RFQ with no quotations, can be cancelled.", 409)
    await session.execute(
        update(Rfq).where(Rfq.id == rfq.id).values(status="cancelled", closed_at=func.now(), updated_at=func.now())
    )
    await session.refresh(rfq)
    if rfq.number:
        await add_event(session, rfq.id, "cancelled", member.company_id)
    return await rfq_view(session, rfq)


# ------------------------------------------------------------------ quotes (buyer only)
async def _quote_views(
    session: DbSession, rfq: Rfq, rows: list[Quotation], thread_ids: dict[str, str] | None = None
) -> list[Any]:
    from saudaro_api.quote_core import quote_out

    return [await quote_out(session, q, with_store=True) for q in rows]


@router.get("/{rfq_id}/quotes", response_model=QuoteList)
async def list_quotes(
    rfq_id: str,
    member: BuyerReader,
    session: DbSession,
    sort: QuoteSort = "price",
    verified: bool = False,
) -> QuoteList:
    from saudaro_api.quote_core import tag_quotes

    rfq = await own_rfq(session, member, rfq_id)
    stmt = select(Quotation).where(Quotation.rfq_id == rfq.id, Quotation.status.in_(LIVE_QUOTE))
    if verified:
        stmt = stmt.join(Company, Company.id == Quotation.seller_company_id).where(Company.verification_level >= 2)
    rows = list((await session.execute(stmt)).scalars().all())
    items = await _quote_views(session, rfq, rows)
    tag_quotes(items)
    keys = {
        "price": lambda i: (i.currency, i.price),
        "lead_time": lambda i: (i.lead_time_days is None, i.lead_time_days or 0),
        "rating": lambda i: -(i.store.rating_avg or Decimal(0)) if i.store else Decimal(0),
        "newest": lambda i: -i.created_at.timestamp(),
    }
    items.sort(key=keys[sort])
    return QuoteList(items=items)


@router.get("/{rfq_id}/compare", response_model=CompareOut)
async def compare_quotes(
    rfq_id: str,
    member: BuyerReader,
    session: DbSession,
    quote_ids: Annotated[list[str], Query(min_length=1, max_length=MAX_COMPARE)],
) -> CompareOut:
    from saudaro_api.quote_core import quote_out, store_certificates

    rfq = await own_rfq(session, member, rfq_id)
    ids = [uuid_or_404(i) for i in dict.fromkeys(quote_ids)]
    rows = (
        (await session.execute(select(Quotation).where(Quotation.rfq_id == rfq.id, Quotation.id.in_(ids))))
        .scalars()
        .all()
    )
    if len(rows) != len(ids):
        raise not_found()
    out = [
        CompareRow(
            quote=await quote_out(session, q, with_store=True),
            certificates=await store_certificates(session, q.seller_company_id),
        )
        for q in rows
    ]
    return CompareOut(items=out)


@router.get("/{rfq_id}/questions", response_model=QuestionList)
async def list_questions(rfq_id: str, member: BuyerReader, session: DbSession) -> QuestionList:
    rfq = await own_rfq(session, member, rfq_id)
    rows = (
        (
            await session.execute(
                select(RfqQuestion).where(RfqQuestion.rfq_id == rfq.id).order_by(RfqQuestion.created_at)
            )
        )
        .scalars()
        .all()
    )
    out = []
    for r in rows:
        name = (
            await session.execute(
                select(StoreProfile.display_name).where(StoreProfile.company_id == r.store_company_id)
            )
        ).scalar_one_or_none()
        out.append(
            QuestionOut(
                id=r.id,
                question=r.question,
                answer=r.answer,
                is_public=r.is_public,
                store_name=name,
                created_at=r.created_at,
                answered_at=r.answered_at,
            )
        )
    return QuestionList(items=out)


@router.post("/{rfq_id}/questions/{question_id}/answer", response_model=QuestionOut)
async def answer_question(
    rfq_id: str, question_id: str, body: AnswerIn, member: BuyerEditor, session: DbSession
) -> QuestionOut:
    rfq = await own_rfq(session, member, rfq_id)
    row = (
        await session.execute(
            select(RfqQuestion)
            .where(RfqQuestion.id == uuid_or_404(question_id), RfqQuestion.rfq_id == rfq.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    if row.answer is not None:
        raise AppError("CONFLICT", "This question already has an answer.", 409)
    await session.execute(
        update(RfqQuestion)
        .where(RfqQuestion.id == row.id)
        .values(answer=body.answer, is_public=body.is_public, answered_by=member.user_id, answered_at=func.now())
    )
    await session.refresh(row)
    await notify(session, [row.store_company_id], "rfq.answer", {"rfq_id": rfq.id})
    name = (
        await session.execute(select(StoreProfile.display_name).where(StoreProfile.company_id == row.store_company_id))
    ).scalar_one_or_none()
    return QuestionOut(
        id=row.id,
        question=row.question,
        answer=row.answer,
        is_public=row.is_public,
        store_name=name,
        created_at=row.created_at,
        answered_at=row.answered_at,
    )

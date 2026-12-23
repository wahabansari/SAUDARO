"""Public RFQ board, the seller side of RFQs, and quotations (doc section 6).

Registered before `routers/rfq.py` so that `/v1/rfqs/for-me` and `/v1/rfqs/link/{token}` are not read as an RFQ id.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from saudaro_api import entitlements, media, ratelimit
from saudaro_api.access import DetailViewer, ListViewer, throttle_subject
from saudaro_api.chat_core import load_thread, refuse_if_blocked
from saudaro_api.deps import DbSession, Member, Svc, require_role
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_m2 import Category, Product, StoreProfile
from saudaro_api.models_m3 import Quotation, QuotationVersion, Rfq, RfqAttachment, RfqInvite, RfqMatch, RfqQuestion
from saudaro_api.notify import notify
from saudaro_api.offer_core import get_or_create_thread, quote_offer, withdraw_quote_offer
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.quote_core import out_of_range, quote_out, thread_id_of, valid_until_ok
from saudaro_api.rfq_core import (
    LIVE_QUOTE,
    add_event,
    audit_as,
    field_errors,
    is_new_company,
    link_hash,
    not_found,
    quote_count,
    uuid_or_404,
)
from saudaro_api.schemas import Currency  # noqa: F401
from saudaro_api.schemas_m3 import (
    AttachmentOut,
    BoardDetail,
    BoardItem,
    BoardNumber,
    BoardPage,
    BoardTotals,
    ForMeItem,
    ForMePage,
    LinkOut,
    NamedOut,
    QuestionIn,
    QuestionOut,
    QuoteIn,
    QuoteOut,
    QuotePatch,
    Slug,
)
from saudaro_api.search import Incoterm, check_depth
from saudaro_api.storage import DEAL_BUCKET, SIGNED_LINK_SECONDS, StorageUnavailable
from saudaro_api.textutil import CountryCode

router = APIRouter(prefix="/v1", tags=["board"])

PAGE = 20
SellerRole = Annotated[Member, Depends(require_role("owner", "admin", "sales"))]


def _signer(svc: Svc) -> CursorSigner:
    return CursorSigner(svc.settings.field_enc_keys.get_secret_value())


async def store_member(session: AsyncSession, member: Member) -> None:
    """The caller's company must have a published store, or the answer is NO_STORE."""
    ok = (
        await session.execute(
            select(StoreProfile.company_id).where(
                StoreProfile.company_id == member.company_id, StoreProfile.status == "published"
            )
        )
    ).first()
    if ok is None:
        raise AppError("NO_STORE", "Publish your store before you quote.", 403)


async def seller_rights(session: AsyncSession, company_id: str, rfq: Rfq) -> str | None:
    """How a store may see an RFQ: matched, invited or quoted (a quote also covers a private link). None = no right."""
    quoted = (
        await session.execute(
            select(Quotation.id).where(Quotation.rfq_id == rfq.id, Quotation.seller_company_id == company_id)
        )
    ).first()
    if quoted:
        return "quoted"
    if (
        await session.execute(
            select(RfqInvite.rfq_id).where(RfqInvite.rfq_id == rfq.id, RfqInvite.store_company_id == company_id)
        )
    ).first():
        return "invited"
    if (
        await session.execute(
            select(RfqMatch.rfq_id).where(RfqMatch.rfq_id == rfq.id, RfqMatch.store_company_id == company_id)
        )
    ).first():
        return "matched"
    return None


async def _category(session: AsyncSession, category_id: str | None) -> NamedOut | None:
    if not category_id:
        return None
    row = (await session.execute(select(Category.slug, Category.name).where(Category.id == category_id))).first()
    return NamedOut(slug=row.slug, name=row.name) if row else None


def _target(rfq: Rfq) -> dict[str, object]:
    return {"target_price": rfq.target_price, "target_currency": rfq.target_currency} if rfq.target_visible else {}


async def _public_detail(session: AsyncSession, rfq: Rfq) -> BoardDetail:
    return BoardDetail(
        number=str(rfq.number),
        status=rfq.status,
        product_name=str(rfq.product_name),
        category=await _category(session, rfq.category_id),
        quantity=rfq.quantity,
        unit=rfq.unit,
        dest_country=rfq.dest_country,
        dest_port=rfq.dest_port,
        incoterm=rfq.incoterm,
        quote_count=await quote_count(session, rfq.id),
        quotes_due_at=rfq.quotes_due_at,
        **_target(rfq),
    )


# ------------------------------------------------------------------ board
@router.get("/board", response_model=BoardPage)
async def board(
    viewer: ListViewer,
    svc: Svc,
    session: DbSession,
    category: Slug | None = None,
    country: CountryCode | None = None,
    incoterm: Incoterm | None = None,
    cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> BoardPage:
    """Guests see public fields only: no buyer, no company, no attachments, no private target price."""
    query = query_hash({"c": category, "k": country, "i": incoterm})
    page = 1
    after: tuple[datetime, str] | None = None
    if cursor:
        payload = _signer(svc).read(cursor, query=query)
        page = int(payload["p"]) + 1
        after = (datetime.fromisoformat(payload["t"]), str(payload["id"]))
    check_depth(page, signed_in=viewer.is_authenticated)
    stmt = select(Rfq).where(Rfq.status == "open", Rfq.visibility == "verified", Rfq.number.is_not(None))
    if category:
        cat = (await session.execute(select(Category.id).where(Category.slug == category))).scalar_one_or_none()
        if cat is None:
            return BoardPage(items=[], totals=await _totals(session))
        children = select(Category.id).where(Category.parent_id == cat)
        stmt = stmt.where(or_(Rfq.category_id == cat, Rfq.category_id.in_(children)))
    if country:
        stmt = stmt.where(Rfq.dest_country == country)
    if incoterm:
        stmt = stmt.where(Rfq.incoterm == incoterm)
    if after:
        stmt = stmt.where(or_(Rfq.published_at < after[0], and_(Rfq.published_at == after[0], Rfq.id < after[1])))
    rows = list(
        (await session.execute(stmt.order_by(Rfq.published_at.desc(), Rfq.id.desc()).limit(PAGE + 1))).scalars()
    )
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    items = [
        BoardItem(
            number=str(r.number),
            product_name=str(r.product_name),
            category=await _category(session, r.category_id),
            quantity=r.quantity,
            unit=r.unit,
            dest_country=r.dest_country,
            dest_port=r.dest_port,
            incoterm=r.incoterm,
            quote_count=await quote_count(session, r.id),
            quotes_due_at=r.quotes_due_at,
            **_target(r),
        )
        for r in rows
    ]
    next_cursor = None
    if more and rows and rows[-1].published_at and (viewer.is_authenticated or page < 5):
        next_cursor = _signer(svc).make(
            {"t": rows[-1].published_at.isoformat(), "id": rows[-1].id, "p": page}, query=query
        )
    return BoardPage(items=items, totals=await _totals(session), next_cursor=next_cursor)


async def _totals(session: AsyncSession) -> BoardTotals:
    open_rows = select(Rfq.id, Rfq.dest_country).where(Rfq.status == "open", Rfq.visibility == "verified").subquery()
    open_now = (await session.execute(select(func.count()).select_from(open_rows))).scalar_one()
    countries = (await session.execute(select(func.count(func.distinct(open_rows.c.dest_country))))).scalar_one()
    first = select(func.min(Quotation.created_at).label("t"), Quotation.rfq_id).group_by(Quotation.rfq_id).subquery()
    median = (
        await session.execute(
            select(func.percentile_cont(0.5).within_group(func.extract("epoch", first.c.t - Rfq.published_at)))
            .select_from(first.join(Rfq, Rfq.id == first.c.rfq_id))
            .where(Rfq.published_at > func.now() - func.make_interval(0, 0, 0, 30))
        )
    ).scalar_one_or_none()
    return BoardTotals(
        open_now=int(open_now),
        countries_asking=int(countries),
        median_hours_to_first_quote=round(float(median) / 3600, 1) if median is not None else None,
    )


async def _full_detail(session: AsyncSession, rfq: Rfq, company_id: str, rights: str) -> BoardDetail:
    detail = (await _public_detail(session, rfq)).model_copy(
        update={
            "full": True,
            "id": rfq.id,
            "specs": rfq.specs,
            "hs_code": rfq.hs_code,
            "delivery_by": rfq.delivery_by,
            "sample_pref": rfq.sample_pref,
            "payment_terms": rfq.payment_terms,
            "packaging": list(rfq.packaging or []),
        }
    )
    detail.my_quote_id = (
        await session.execute(
            select(Quotation.id).where(
                Quotation.rfq_id == rfq.id, Quotation.seller_company_id == company_id, Quotation.status.in_(LIVE_QUOTE)
            )
        )
    ).scalar_one_or_none()
    detail.my_thread_id = await thread_id_of(session, rfq.id, company_id)
    if rights == "quoted":  # buyer name and files only once the store has quoted
        name = (
            await session.execute(select(Company.legal_name).where(Company.id == rfq.buyer_company_id))
        ).scalar_one()
        files = (await session.execute(select(RfqAttachment).where(RfqAttachment.rfq_id == rfq.id))).scalars().all()
        detail.buyer_name = name
        detail.attachments = [AttachmentOut(id=a.id, name=a.name, mime=a.mime, size_bytes=a.size_bytes) for a in files]
    return detail


@router.get("/board/{number}", response_model=BoardDetail)
async def board_detail(number: BoardNumber, viewer: DetailViewer, session: DbSession) -> BoardDetail:
    rfq = (await session.execute(select(Rfq).where(Rfq.number == number))).scalar_one_or_none()
    if rfq is None:
        raise not_found()
    rights = await seller_rights(session, viewer.company_id, rfq) if viewer.company_id else None
    if rights:
        return await _full_detail(session, rfq, str(viewer.company_id), rights)
    if rfq.status != "open" or rfq.visibility != "verified":
        raise not_found()  # private, invited or closed RFQs do not exist for outsiders
    return await _public_detail(session, rfq)


@router.get("/board/{number}/attachments/{attachment_id}/link", response_model=LinkOut)
async def board_file_link(
    number: BoardNumber, attachment_id: str, viewer: DetailViewer, svc: Svc, session: DbSession
) -> LinkOut:
    rfq = (await session.execute(select(Rfq).where(Rfq.number == number))).scalar_one_or_none()
    if rfq is None or not viewer.company_id or await seller_rights(session, viewer.company_id, rfq) != "quoted":
        raise not_found()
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
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from None
    return LinkOut(url=url, expires_in=SIGNED_LINK_SECONDS)


# ------------------------------------------------------------------ seller side
@router.get("/rfqs/for-me", response_model=ForMePage)
async def rfqs_for_me(
    member: SellerRole, session: DbSession, status: Annotated[str, Query(pattern="^(new|quoted|all)$")] = "all"
) -> ForMePage:
    await store_member(session, member)
    mine = select(Quotation.rfq_id).where(
        Quotation.seller_company_id == member.company_id, Quotation.status.in_(LIVE_QUOTE)
    )
    stmt = select(Rfq).where(
        Rfq.status == "open",
        or_(
            Rfq.id.in_(select(RfqMatch.rfq_id).where(RfqMatch.store_company_id == member.company_id)),
            Rfq.id.in_(select(RfqInvite.rfq_id).where(RfqInvite.store_company_id == member.company_id)),
        ),
    )
    if status == "new":
        stmt = stmt.where(Rfq.id.not_in(mine))
    elif status == "quoted":
        stmt = stmt.where(Rfq.id.in_(mine))
    rows = (await session.execute(stmt.order_by(Rfq.published_at.desc()).limit(50))).scalars().all()
    quoted = set((await session.execute(mine)).scalars())
    return ForMePage(
        items=[
            ForMeItem(
                id=r.id,
                number=str(r.number),
                product_name=str(r.product_name),
                quantity=r.quantity,
                unit=r.unit,
                dest_country=r.dest_country,
                quotes_due_at=r.quotes_due_at,
                quoted=r.id in quoted,
            )
            for r in rows
        ]
    )


@router.get("/rfqs/link/{token}", response_model=BoardDetail)
async def rfq_by_link(token: str, viewer: DetailViewer, session: DbSession) -> BoardDetail:
    """A private-link RFQ. Only the hash is stored; a wrong or rotated token is a plain 404."""
    if len(token) > 100:
        raise not_found()
    rfq = (
        await session.execute(select(Rfq).where(Rfq.link_hash == link_hash(token), Rfq.visibility == "private_link"))
    ).scalar_one_or_none()
    if rfq is None or rfq.status != "open":
        raise not_found()
    if viewer.company_id:
        rights = await seller_rights(session, viewer.company_id, rfq)
        return await _full_detail(session, rfq, viewer.company_id, rights or "linked")
    return await _public_detail(session, rfq)


async def _open_rfq_for_store(session: AsyncSession, member: Member, rfq_id: str, link: str | None) -> Rfq:
    """The RFQ, if this store may act on it: matched, invited, already quoted, or holding the private link."""
    rfq = (
        await session.execute(select(Rfq).where(Rfq.id == uuid_or_404(rfq_id)).with_for_update())
    ).scalar_one_or_none()
    if rfq is None or rfq.buyer_company_id == member.company_id:
        raise not_found()
    rights = await seller_rights(session, member.company_id, rfq)
    via_link = link is not None and rfq.link_hash == link_hash(link) and rfq.visibility == "private_link"
    if rights is None and not via_link:
        if rfq.status == "open" and rfq.visibility == "verified":
            raise AppError("NOT_MATCHED", "This RFQ was not sent to your store.", 403)
        raise not_found()
    return rfq


@router.post("/rfqs/{rfq_id}/questions", response_model=QuestionOut, status_code=201)
async def ask_question(rfq_id: str, body: QuestionIn, member: SellerRole, svc: Svc, session: DbSession) -> QuestionOut:
    await store_member(session, member)
    rfq = await _open_rfq_for_store(session, member, rfq_id, None)
    if rfq.status != "open":
        raise AppError("RFQ_NOT_OPEN", "This RFQ no longer takes questions.", 409)
    await throttle_subject(svc, ratelimit.RFQ_QUESTION, member.company_id)
    row = RfqQuestion(rfq_id=rfq.id, store_company_id=member.company_id, question=body.question)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    await add_event(session, rfq.id, "edited", member.company_id, {"question": True})
    await notify(session, [rfq.buyer_company_id], "rfq.question", {"rfq_id": rfq.id}, actor=member.company_id)
    return QuestionOut(
        id=row.id, question=row.question, answer=None, is_public=False, created_at=row.created_at, answered_at=None
    )


@router.get("/rfqs/{rfq_id}/my-questions", response_model=list[QuestionOut])
async def my_questions(rfq_id: str, member: SellerRole, session: DbSession) -> list[QuestionOut]:
    """The store's own questions, plus public answers to other stores' questions."""
    await store_member(session, member)
    rfq = await _open_rfq_for_store(session, member, rfq_id, None)
    rows = (
        (
            await session.execute(
                select(RfqQuestion)
                .where(
                    RfqQuestion.rfq_id == rfq.id,
                    or_(
                        RfqQuestion.store_company_id == member.company_id,
                        and_(RfqQuestion.is_public, RfqQuestion.answer.is_not(None)),
                    ),
                )
                .order_by(RfqQuestion.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        QuestionOut(
            id=r.id,
            question=r.question,
            answer=r.answer,
            is_public=r.is_public,
            created_at=r.created_at,
            answered_at=r.answered_at,
        )
        for r in rows
    ]


# ------------------------------------------------------------------ quotations
async def _check_quote(rfq: Rfq, body_price, body_currency, body_qty, valid_until, confirm: bool) -> None:  # type: ignore[no-untyped-def]
    if valid_until is not None and not valid_until_ok(valid_until):
        raise field_errors([{"field": "valid_until", "message": "Validity is 1 hour to 90 days from now."}])
    bad = out_of_range(rfq, body_price, body_currency, body_qty)
    if bad and not confirm:
        raise AppError(
            "QUOTE_OUT_OF_RANGE", "This looks mistyped. Check it and confirm to send.", 422, extra={"fields": bad}
        )


@router.post("/rfqs/{rfq_id}/quotes", response_model=QuoteOut, status_code=201)
async def send_quote(
    rfq_id: str,
    body: QuoteIn,
    request: Request,
    member: SellerRole,
    svc: Svc,
    session: DbSession,
    link: Annotated[str | None, Query(max_length=100)] = None,
) -> QuoteOut:
    await store_member(session, member)
    rfq = await _open_rfq_for_store(session, member, rfq_id, link)
    if rfq.status != "open":
        raise AppError("RFQ_NOT_OPEN", "This RFQ is not open for quotations.", 409)
    if rfq.quotes_due_at and rfq.quotes_due_at <= datetime.now(UTC):
        raise AppError("RFQ_NOT_OPEN", "This RFQ is not open for quotations.", 409)
    new = await is_new_company(session, member.company_id)
    await throttle_subject(svc, ratelimit.QUOTE_SEND_NEW if new else ratelimit.QUOTE_SEND, member.company_id)
    live = (
        await session.execute(
            select(Quotation.id).where(
                Quotation.rfq_id == rfq.id,
                Quotation.seller_company_id == member.company_id,
                Quotation.status.in_(LIVE_QUOTE),
            )
        )
    ).first()
    if live:
        raise AppError("QUOTE_EXISTS", "Your store already quoted. Revise that quotation instead.", 409)
    await refuse_if_blocked(session, member.company_id, rfq.buyer_company_id)
    await _check_quote(rfq, body.price, body.currency, body.qty_available, body.valid_until, body.confirm)
    await entitlements.consume(session, member.company_id, "quotes")  # the plan's monthly quotations
    product_id = None
    if body.product_slug:
        product_id = (
            await session.execute(
                select(Product.id).where(
                    Product.company_id == member.company_id,
                    Product.slug == body.product_slug,
                    Product.status == "published",
                )
            )
        ).scalar_one_or_none()
        if product_id is None:
            raise field_errors([{"field": "product_slug", "message": "Choose one of your published products."}])
    quote = Quotation(
        rfq_id=rfq.id,
        seller_company_id=member.company_id,
        created_by=member.user_id,
        product_id=product_id,
        price=body.price,
        currency=body.currency,
        qty_available=body.qty_available,
        unit=body.unit,
        incoterm=body.incoterm,
        port=body.port,
        payment_terms=body.payment_terms,
        lead_time_days=body.lead_time_days,
        moq=body.moq,
        sample_policy=body.sample_policy,
        valid_until=body.valid_until,
        note=body.note,
    )
    session.add(quote)
    await session.flush()
    await session.refresh(quote)
    await add_event(session, rfq.id, "quote_received", member.company_id, {"quotation_id": quote.id})
    await audit_as(session, request, member, "quote.sent", {"rfq_id": rfq.id, "quotation_id": quote.id})
    thread, _ = await get_or_create_thread(
        session, buyer=rfq.buyer_company_id, seller=member.company_id, kind="rfq", rfq_id=rfq.id, quotation_id=quote.id
    )
    thread.quotation_id = quote.id
    await quote_offer(session, thread, quote, member.user_id, revised=False)
    await notify(
        session,
        [rfq.buyer_company_id],
        "rfq.quote_received",
        {"rfq_id": rfq.id, "quotation_id": quote.id, "thread_id": thread.id},
        actor=member.company_id,
    )
    return await quote_out(session, quote, thread_id=thread.id)


async def _own_quote(session: AsyncSession, member: Member, quote_id: str) -> Quotation:
    row = (
        await session.execute(
            select(Quotation)
            .where(Quotation.id == uuid_or_404(quote_id), Quotation.seller_company_id == member.company_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    return row


@router.patch("/quotes/{quote_id}", response_model=QuoteOut)
async def revise_quote(
    quote_id: str, body: QuotePatch, request: Request, member: SellerRole, session: DbSession
) -> QuoteOut:
    q = await _own_quote(session, member, quote_id)
    rfq = (await session.execute(select(Rfq).where(Rfq.id == q.rfq_id).with_for_update())).scalar_one()
    if q.status not in ("sent", "revised") or rfq.status != "open":
        raise AppError("CONFLICT", "This quotation can no longer be revised.", 409)
    changes = {
        k: getattr(body, k)
        for k in body.model_fields_set - {"confirm"}
        if getattr(body, k) is not None or k in ("note", "payment_terms")
    }
    if not changes:
        raise field_errors([{"field": "body", "message": "Change at least one field."}])
    price = changes.get("price", q.price)
    currency = changes.get("currency", q.currency)
    qty = changes.get("qty_available", q.qty_available)
    await _check_quote(rfq, price, currency, qty, changes.get("valid_until"), body.confirm)
    session.add(
        QuotationVersion(
            quotation_id=q.id,
            version=q.version,
            price=q.price,
            currency=q.currency,
            qty_available=q.qty_available,
            payment_terms=q.payment_terms,
            lead_time_days=q.lead_time_days,
            valid_until=q.valid_until,
        )
    )
    await session.flush()
    await session.execute(
        update(Quotation)
        .where(Quotation.id == q.id)
        .values(**changes, version=q.version + 1, status="revised", updated_at=func.now())
    )
    await session.refresh(q)
    await add_event(session, rfq.id, "quote_revised", member.company_id, {"quotation_id": q.id, "version": q.version})
    await audit_as(session, request, member, "quote.revised", {"quotation_id": q.id, "version": q.version})
    thread_id = await thread_id_of(session, rfq.id, member.company_id)
    if thread_id:
        thread = await load_thread(session, member.company_id, thread_id, lock=True)
        await quote_offer(session, thread, q, member.user_id, revised=True)
    await notify(
        session,
        [rfq.buyer_company_id],
        "rfq.quote_revised",
        {"rfq_id": rfq.id, "quotation_id": q.id, "thread_id": thread_id},
        actor=member.company_id,
    )
    return await quote_out(session, q, thread_id=thread_id)


@router.post("/quotes/{quote_id}/withdraw", response_model=QuoteOut)
async def withdraw_quote(quote_id: str, member: SellerRole, session: DbSession) -> QuoteOut:
    q = await _own_quote(session, member, quote_id)
    if q.status not in ("sent", "revised"):
        raise AppError("CONFLICT", "This quotation cannot be withdrawn.", 409)
    await session.execute(
        update(Quotation).where(Quotation.id == q.id).values(status="withdrawn", updated_at=func.now())
    )
    await session.refresh(q)
    thread_id = await thread_id_of(session, q.rfq_id, member.company_id)
    if thread_id:
        await withdraw_quote_offer(session, await load_thread(session, member.company_id, thread_id, lock=True), q)
    return await quote_out(session, q, thread_id=thread_id)


@router.post("/quotes/{quote_id}/file", response_model=QuoteOut)
async def upload_quote_file(
    quote_id: str, file: Annotated[UploadFile, File()], member: SellerRole, svc: Svc, session: DbSession
) -> QuoteOut:
    q = await _own_quote(session, member, quote_id)
    if q.status not in ("sent", "revised"):
        raise AppError("CONFLICT", "This quotation can no longer change.", 409)
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, member.user_id)
    data = await media.read_limited(file, media.LIMIT_DOCUMENT)
    if media.detect_type(data, {"application/pdf"}) != "application/pdf":
        raise media.not_allowed()
    await run_in_threadpool(media.inspect_pdf, data)
    path = media.new_object_path(member.company_id, "application/pdf")
    try:
        await svc.storage.put(DEAL_BUCKET, path, data, "application/pdf")
    except StorageUnavailable:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from None
    await session.execute(update(Quotation).where(Quotation.id == q.id).values(file_path=path, updated_at=func.now()))
    await session.refresh(q)
    return await quote_out(session, q)

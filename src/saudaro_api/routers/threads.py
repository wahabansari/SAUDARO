"""Negotiation threads (doc sections 5 and 6): list, open, messages, files, read state, typing, mute, block."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from sqlalchemy import and_, delete, exists, false, func, or_, select, update
from sqlalchemy.orm import aliased
from starlette.concurrency import run_in_threadpool

from saudaro_api import media, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.chat_core import (
    DELETE_WINDOW_SECONDS,
    SENDER_ROLES,
    add_message,
    block_state,
    both,
    ensure_member,
    load_thread,
    messages_out,
    other_last_read,
    other_of,
    refuse_if_blocked,
)
from saudaro_api.contactguard import guard
from saudaro_api.deps import AnyMember, DbSession, Member, Svc, require_role
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_chat import Block, Message, Notification, Offer, Thread, ThreadAttachment, ThreadMember
from saudaro_api.models_m2 import Product, StoreProfile
from saudaro_api.models_m3 import Quotation, Rfq
from saudaro_api.notify import notify
from saudaro_api.offer_core import get_or_create_thread
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.realtime import notify_event, thread_event
from saudaro_api.rfq_core import audit_as, not_found, uuid_or_404
from saudaro_api.schemas_chat import (
    MessageIn,
    MessageOut,
    MessagePage,
    ReadIn,
    RequestDetailsIn,
    ThreadDetail,
    ThreadIn,
    ThreadOut,
    ThreadPage,
    ThreadTab,
)
from saudaro_api.schemas_m3 import LinkOut
from saudaro_api.storage import DEAL_BUCKET, SIGNED_LINK_SECONDS, StorageUnavailable
from saudaro_api.thread_views import thread_cards, thread_detail, unread_by_thread

router = APIRouter(prefix="/v1", tags=["threads"])
Sender = Annotated[Member, Depends(require_role(*SENDER_ROLES))]
PAGE = 20
MAX_FILES = 100


def _signer(svc: Svc) -> CursorSigner:
    return CursorSigner(svc.settings.field_enc_keys.get_secret_value())


def _storage_down() -> AppError:
    return AppError("STORAGE_UNAVAILABLE", "File storage is not available right now. Try again soon.", 503)


# ------------------------------------------------------------------ list and open
def _mine(company_id: str):  # type: ignore[no-untyped-def]
    return or_(Thread.buyer_company_id == company_id, Thread.seller_company_id == company_id)


@router.get("/threads", response_model=ThreadPage)
async def list_threads(
    member: AnyMember,
    svc: Svc,
    session: DbSession,
    tab: ThreadTab = "all",
    q: Annotated[str | None, Query(min_length=2, max_length=80)] = None,
    cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> ThreadPage:
    me = member.company_id
    sort_at = func.coalesce(Thread.last_message_at, Thread.created_at)
    query = select(Thread).where(_mine(me))
    if tab == "orders":
        query = query.where(false())  # orders start in Module 4
    elif tab == "offers":
        query = query.where(exists().where(Offer.thread_id == Thread.id, Offer.status == "pending"))
    elif tab == "unread":
        tm = aliased(ThreadMember)
        query = query.where(
            exists().where(
                Message.thread_id == Thread.id,
                Message.sender_company_id.is_not(None),
                Message.sender_company_id != me,
                Message.hidden_at.is_(None),
                Message.id
                > func.coalesce(
                    select(tm.last_read_message_id)
                    .where(tm.thread_id == Thread.id, tm.user_id == member.user_id)
                    .scalar_subquery(),
                    0,
                ),
            )
        )
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        buyer_store, seller_store = aliased(StoreProfile), aliased(StoreProfile)
        query = (
            query.outerjoin(Rfq, Rfq.id == Thread.rfq_id)
            .outerjoin(Product, Product.id == Thread.product_id)
            .outerjoin(buyer_store, buyer_store.company_id == Thread.buyer_company_id)
            .outerjoin(seller_store, seller_store.company_id == Thread.seller_company_id)
            .where(
                or_(
                    Rfq.number.ilike(like),
                    Rfq.product_name.ilike(like),
                    Product.title.ilike(like),
                    buyer_store.display_name.ilike(like),
                    seller_store.display_name.ilike(like),
                )
            )
        )
    signer = _signer(svc)
    qh = query_hash({"tab": tab, "q": q, "c": me})
    if cursor:
        c = signer.read(cursor, query=qh)
        at = datetime.fromisoformat(c["t"])
        query = query.where(or_(sort_at < at, and_(sort_at == at, Thread.id < c["i"])))
    rows = (await session.execute(query.order_by(sort_at.desc(), Thread.id.desc()).limit(PAGE + 1))).scalars().all()
    page, more = list(rows[:PAGE]), len(rows) > PAGE
    next_cursor = None
    if more and page:
        edge = page[-1]
        next_cursor = signer.make({"t": (edge.last_message_at or edge.created_at).isoformat(), "i": edge.id}, query=qh)
    return ThreadPage(
        items=await thread_cards(session, member, page), next_cursor=next_cursor, counts=await _counts(session, member)
    )


async def _counts(session: DbSession, member: Member) -> dict[str, int]:
    me = member.company_id
    ids = list((await session.execute(select(Thread.id).where(_mine(me)))).scalars())
    unread = await unread_by_thread(session, member.user_id, me, ids)
    offers = (
        (
            await session.execute(
                select(func.count(func.distinct(Offer.thread_id))).where(
                    Offer.thread_id.in_(ids), Offer.status == "pending"
                )
            )
        ).scalar_one()
        if ids
        else 0
    )
    return {"all": len(ids), "unread": len(unread), "offers": int(offers), "orders": 0}


@router.post("/threads", response_model=ThreadOut)
async def open_thread(body: ThreadIn, response: Response, member: Sender, svc: Svc, session: DbSession) -> ThreadOut:
    """The existing thread, or a new one. Product: the caller is the buyer. Store with RFQ: the caller owns the RFQ."""
    await throttle_subject(svc, ratelimit.THREAD_CREATE, member.company_id)
    if body.product_id:
        product = (
            await session.execute(
                select(Product.id, Product.company_id).where(
                    Product.id == str(body.product_id), Product.status == "published"
                )
            )
        ).first()
        if product is None or product.company_id == member.company_id:
            raise not_found()
        await _require_open_store(session, product.company_id)
        await refuse_if_blocked(session, member.company_id, product.company_id)
        thread, created = await get_or_create_thread(
            session, buyer=member.company_id, seller=product.company_id, kind="product", product_id=product.id
        )
    else:
        rfq = (
            await session.execute(
                select(Rfq).where(Rfq.id == str(body.rfq_id), Rfq.buyer_company_id == member.company_id)
            )
        ).scalar_one_or_none()
        seller_id = (
            await session.execute(select(StoreProfile.company_id).where(StoreProfile.slug == body.store_slug))
        ).scalar_one_or_none()
        if rfq is None or seller_id is None:
            raise not_found()
        quoted = (
            await session.execute(
                select(Quotation.id).where(Quotation.rfq_id == rfq.id, Quotation.seller_company_id == seller_id)
            )
        ).first()
        if quoted is None:
            raise not_found()
        await refuse_if_blocked(session, member.company_id, seller_id)
        thread, created = await get_or_create_thread(
            session, buyer=member.company_id, seller=seller_id, kind="rfq", rfq_id=rfq.id
        )
    await ensure_member(session, thread.id, member.user_id, member.company_id)
    response.status_code = 201 if created else 200
    return (await thread_cards(session, member, [thread]))[0]


async def _require_open_store(session: DbSession, company_id: str) -> None:
    ok = (
        await session.execute(
            select(StoreProfile.company_id).where(
                StoreProfile.company_id == company_id, StoreProfile.status == "published"
            )
        )
    ).first()
    if ok is None:
        raise not_found()


@router.get("/threads/{thread_id}", response_model=ThreadDetail)
async def get_thread(thread_id: str, member: AnyMember, session: DbSession) -> ThreadDetail:
    thread = await load_thread(session, member.company_id, thread_id)
    await ensure_member(session, thread.id, member.user_id, member.company_id)
    return await thread_detail(session, member, thread)


# ------------------------------------------------------------------ messages
@router.get("/threads/{thread_id}/messages", response_model=MessagePage)
async def list_messages(
    thread_id: str,
    member: AnyMember,
    session: DbSession,
    before: Annotated[int | None, Query(ge=1, le=2**62)] = None,
    after: Annotated[int | None, Query(ge=0, le=2**62)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
) -> MessagePage:
    thread = await load_thread(session, member.company_id, thread_id)
    query = select(Message).where(Message.thread_id == thread.id)
    if after is not None:
        rows = list(
            (await session.execute(query.where(Message.id > after).order_by(Message.id).limit(limit + 1))).scalars()
        )
        more = len(rows) > limit
        rows = rows[:limit]
    else:
        if before is not None:
            query = query.where(Message.id < before)
        newest = list((await session.execute(query.order_by(Message.id.desc()).limit(limit + 1))).scalars())
        more = len(newest) > limit
        rows = list(reversed(newest[:limit]))
    return MessagePage(
        items=await messages_out(session, rows, member.company_id),
        has_more=more,
        other_last_read_id=await other_last_read(session, thread, member.company_id),
    )


async def _sender_region(session: DbSession, company_id: str) -> str | None:
    return (await session.execute(select(Company.country).where(Company.id == company_id))).scalar_one_or_none()


@router.post("/threads/{thread_id}/messages", response_model=MessageOut, status_code=201)
async def send_message(
    thread_id: str, body: MessageIn, response: Response, request: Request, member: Sender, svc: Svc, session: DbSession
) -> MessageOut:
    thread = await load_thread(session, member.company_id, thread_id, lock=True)
    if thread.status == "closed":
        raise AppError("THREAD_CLOSED", "This conversation is closed.", 409)
    await refuse_if_blocked(session, member.company_id, other_of(thread, member.company_id))
    client_id = str(body.client_id)
    again = (
        await session.execute(select(Message).where(Message.thread_id == thread.id, Message.client_id == client_id))
    ).scalar_one_or_none()
    if again is not None:
        if again.sender_company_id != member.company_id:
            raise not_found()
        response.status_code = 200  # a retry after a dropped connection returns the first message
        return (await messages_out(session, [again], member.company_id))[0]
    await throttle_subject(svc, ratelimit.MESSAGE_SEND, member.user_id)
    checked = guard(
        body.body, region=await _sender_region(session, member.company_id), deal_agreed=thread.status == "deal"
    )
    row = await add_message(
        session,
        thread,
        type="text",
        sender_user_id=member.user_id,
        sender_company_id=member.company_id,
        body=checked.text,
        client_id=client_id,
        masked=checked.masked,
        original_body=body.body if checked.masked else None,
    )
    tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
    tm.last_read_message_id = row.id
    await notify(
        session,
        [other_of(thread, member.company_id)],
        "thread.message",
        {"thread_id": thread.id},
        actor=member.company_id,
    )
    out = (await messages_out(session, [row], member.company_id))[0]
    out.masked_warning = checked.masked
    return out


@router.delete("/threads/{thread_id}/messages/{message_id}", status_code=204)
async def remove_message(thread_id: str, message_id: int, member: Sender, session: DbSession) -> None:
    thread = await load_thread(session, member.company_id, thread_id)
    row = (
        await session.execute(select(Message).where(Message.id == message_id, Message.thread_id == thread.id))
    ).scalar_one_or_none()
    if row is None or row.type not in ("text", "file"):
        raise not_found()
    if row.sender_user_id != member.user_id:
        raise AppError("FORBIDDEN", "You can remove only your own messages.", 403)
    if row.hidden_at is not None:
        return
    if datetime.now(UTC) - row.created_at > timedelta(seconds=DELETE_WINDOW_SECONDS):
        raise AppError("TOO_LATE", "A message can be removed within 5 minutes.", 409)
    row.hidden_at = datetime.now(UTC)
    await session.flush()
    await thread_event(session, thread.id, "message", "message.new", both(thread), {"message_id": row.id})


@router.post("/threads/{thread_id}/read", status_code=204)
async def mark_read(thread_id: str, body: ReadIn, member: AnyMember, session: DbSession) -> None:
    thread = await load_thread(session, member.company_id, thread_id)
    tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
    newest = thread.last_message_id or 0
    target = min(body.last_message_id, newest)
    if target > tm.last_read_message_id:  # never moves back
        tm.last_read_message_id = target
        await session.flush()
        await thread_event(
            session,
            thread.id,
            "read",
            "thread.read",
            both(thread),
            {"last_message_id": target, "by": member.company_id},
        )
    await session.execute(
        update(Notification)
        .where(
            Notification.user_id == member.user_id,
            Notification.kind == "thread.message",
            Notification.read_at.is_(None),
            Notification.data["thread_id"].astext == thread.id,
        )
        .values(read_at=func.now())
    )


@router.post("/threads/{thread_id}/typing", status_code=204)
async def typing(thread_id: str, member: Sender, svc: Svc, session: DbSession) -> None:
    thread = await load_thread(session, member.company_id, thread_id)
    await throttle_subject(svc, ratelimit.TYPING, f"{member.user_id}:{thread.id}")
    await notify_event(
        session,
        "typing",
        companies=[other_of(thread, member.company_id)],
        skip_user=member.user_id,
        data={"thread_id": thread.id},
    )


@router.put("/threads/{thread_id}/mute", status_code=204)
async def mute(thread_id: str, member: AnyMember, session: DbSession) -> None:
    thread = await load_thread(session, member.company_id, thread_id)
    tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
    tm.muted = True


@router.delete("/threads/{thread_id}/mute", status_code=204)
async def unmute(thread_id: str, member: AnyMember, session: DbSession) -> None:
    thread = await load_thread(session, member.company_id, thread_id)
    tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
    tm.muted = False


# ------------------------------------------------------------------ files
@router.post("/threads/{thread_id}/files", response_model=MessageOut, status_code=201)
async def send_file(
    thread_id: str,
    file: Annotated[UploadFile, File()],
    client_id: Annotated[str, Query(min_length=36, max_length=36)],
    member: Sender,
    svc: Svc,
    session: DbSession,
) -> MessageOut:
    thread = await load_thread(session, member.company_id, thread_id, lock=True)
    if thread.status == "closed":
        raise AppError("THREAD_CLOSED", "This conversation is closed.", 409)
    await refuse_if_blocked(session, member.company_id, other_of(thread, member.company_id))
    cid = uuid_or_404(client_id)
    again = (
        await session.execute(select(Message).where(Message.thread_id == thread.id, Message.client_id == cid))
    ).scalar_one_or_none()
    if again is not None and again.sender_company_id == member.company_id:
        return (await messages_out(session, [again], member.company_id))[0]
    count = (await session.execute(select(func.count()).where(ThreadAttachment.thread_id == thread.id))).scalar_one()
    if count >= MAX_FILES:
        raise AppError("ATTACHMENT_LIMIT", "A conversation can hold 100 files.", 409)
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, member.user_id)
    data = await media.read_limited(file, media.LIMIT_ATTACHMENT)
    mime = await run_in_threadpool(media.check_attachment, data)
    path = f"threads/{thread.id}/{media.new_object_path(member.company_id, mime).split('/', 1)[1]}"
    try:
        await svc.storage.put(DEAL_BUCKET, path, data, mime)
    except StorageUnavailable:
        raise _storage_down() from None
    att = ThreadAttachment(
        thread_id=thread.id,
        uploader_user_id=member.user_id,
        file_path=path,
        name=media.display_name(file.filename),
        mime=mime,
        size_bytes=len(data),
        sha256=media.sha256(data),
    )
    session.add(att)
    await session.flush()
    row = await add_message(
        session,
        thread,
        type="file",
        sender_user_id=member.user_id,
        sender_company_id=member.company_id,
        client_id=cid,
        attachment_id=att.id,
    )
    tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
    tm.last_read_message_id = row.id
    await notify(
        session,
        [other_of(thread, member.company_id)],
        "thread.message",
        {"thread_id": thread.id},
        actor=member.company_id,
    )
    return (await messages_out(session, [row], member.company_id))[0]


@router.get("/threads/{thread_id}/files/{file_id}/link", response_model=LinkOut)
async def file_link(
    thread_id: str, file_id: str, request: Request, member: AnyMember, svc: Svc, session: DbSession
) -> LinkOut:
    thread = await load_thread(session, member.company_id, thread_id)
    row = (
        await session.execute(
            select(ThreadAttachment).where(
                ThreadAttachment.id == uuid_or_404(file_id), ThreadAttachment.thread_id == thread.id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    await throttle_subject(svc, ratelimit.DOCUMENT_LINK_PER_USER, member.user_id)
    try:
        url = await svc.storage.signed_url(DEAL_BUCKET, row.file_path, SIGNED_LINK_SECONDS)
    except StorageUnavailable:
        raise _storage_down() from None
    await audit_as(session, request, member, "thread.file_link", {"thread_id": thread.id, "file_id": row.id})
    return LinkOut(url=url, expires_in=SIGNED_LINK_SECONDS)


# ------------------------------------------------------------------ block
@router.put("/companies/{company_id}/block", status_code=204)
async def block(company_id: str, request: Request, member: Sender, session: DbSession) -> None:
    other = uuid_or_404(company_id)
    exists_ = (await session.execute(select(Company.id).where(Company.id == other))).first()
    if exists_ is None or other == member.company_id:
        raise not_found()
    already = await session.get(Block, (member.company_id, other))
    if already is None:
        session.add(Block(blocker_company_id=member.company_id, blocked_company_id=other))
        await audit_as(session, request, member, "company.blocked", {"company_id": other})


@router.delete("/companies/{company_id}/block", status_code=204)
async def unblock(company_id: str, member: Sender, session: DbSession) -> None:
    await session.execute(
        delete(Block).where(
            Block.blocker_company_id == member.company_id, Block.blocked_company_id == uuid_or_404(company_id)
        )
    )


# ------------------------------------------------------------------ ask several stores for details
@router.post("/rfqs/{rfq_id}/request-details", status_code=204)
async def request_details(rfq_id: str, body: RequestDetailsIn, member: Sender, svc: Svc, session: DbSession) -> None:
    """One message in the thread of each chosen quotation, from the buyer. The contact guard applies as in any message."""
    rfq = (
        await session.execute(
            select(Rfq).where(Rfq.id == uuid_or_404(rfq_id), Rfq.buyer_company_id == member.company_id)
        )
    ).scalar_one_or_none()
    if rfq is None:
        raise not_found()
    quotes = (
        (
            await session.execute(
                select(Quotation).where(Quotation.rfq_id == rfq.id, Quotation.id.in_([str(i) for i in body.quote_ids]))
            )
        )
        .scalars()
        .all()
    )
    if len(quotes) != len(set(body.quote_ids)):
        raise not_found()
    await throttle_subject(svc, ratelimit.MESSAGE_SEND, member.user_id)
    region = await _sender_region(session, member.company_id)
    checked = guard(body.message, region=region, deal_agreed=False)
    for q in quotes:
        thread = (
            await session.execute(
                select(Thread)
                .where(
                    Thread.rfq_id == rfq.id,
                    Thread.buyer_company_id == member.company_id,
                    Thread.seller_company_id == q.seller_company_id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if thread is None or thread.status == "closed":
            continue
        if any(await block_state(session, member.company_id, q.seller_company_id)):
            continue
        row = await add_message(
            session,
            thread,
            type="text",
            sender_user_id=member.user_id,
            sender_company_id=member.company_id,
            body=checked.text,
            masked=checked.masked,
            original_body=body.message if checked.masked else None,
        )
        tm = await ensure_member(session, thread.id, member.user_id, member.company_id)
        tm.last_read_message_id = row.id
        await notify(
            session, [q.seller_company_id], "thread.message", {"thread_id": thread.id}, actor=member.company_id
        )

"""In-app notifications and the header badges (doc sections 6 and 7)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import and_, func, or_, select, update

from saudaro_api.deps import DbSession, SignedIn, Svc
from saudaro_api.models import CompanyMember
from saudaro_api.models_chat import Notification, Thread
from saudaro_api.models_m3 import Quotation, Rfq
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.schemas_chat import NotificationOut, NotificationPage, NotificationsReadIn, UnreadOut
from saudaro_api.thread_views import unread_by_thread

router = APIRouter(prefix="/v1", tags=["notifications"])
PAGE = 20


@router.get("/notifications", response_model=NotificationPage)
async def list_notifications(
    user: SignedIn,
    svc: Svc,
    session: DbSession,
    unread: bool = False,
    cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> NotificationPage:
    query = select(Notification).where(Notification.user_id == user.id)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    signer = CursorSigner(svc.settings.field_enc_keys.get_secret_value())
    qh = query_hash({"u": unread, "id": user.id})
    if cursor:
        c = signer.read(cursor, query=qh)
        at = datetime.fromisoformat(c["t"])
        query = query.where(
            or_(Notification.created_at < at, and_(Notification.created_at == at, Notification.id < c["i"]))
        )
    rows = (
        (await session.execute(query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(PAGE + 1)))
        .scalars()
        .all()
    )
    page = list(rows[:PAGE])
    nxt = signer.make({"t": page[-1].created_at.isoformat(), "i": page[-1].id}, query=qh) if len(rows) > PAGE else None
    count = (
        await session.execute(
            select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
    ).scalar_one()
    return NotificationPage(
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body_short=n.body_short,
                link=n.link,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in page
        ],
        unread=int(count),
        next_cursor=nxt,
    )


@router.post("/notifications/read", status_code=204)
async def mark_notifications(body: NotificationsReadIn, user: SignedIn, session: DbSession) -> None:
    query = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if not body.all:
        query = query.where(Notification.id.in_([str(i) for i in body.ids or []]))
    await session.execute(query.values(read_at=func.now()))


@router.get("/me/unread", response_model=UnreadOut)
async def unread(user: SignedIn, session: DbSession) -> UnreadOut:
    notifications = (
        await session.execute(
            select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
    ).scalar_one()
    member = (
        await session.execute(
            select(CompanyMember.company_id).where(CompanyMember.user_id == user.id, CompanyMember.status == "active")
        )
    ).scalar_one_or_none()
    if member is None:
        return UnreadOut(notifications=int(notifications), threads=0, rfqs_awaiting=0)
    ids = list(
        (
            await session.execute(
                select(Thread.id).where(or_(Thread.buyer_company_id == member, Thread.seller_company_id == member))
            )
        ).scalars()
    )
    threads = len(await unread_by_thread(session, user.id, member, ids))
    awaiting = (
        await session.execute(
            select(func.count(func.distinct(Rfq.id)))
            .join(Quotation, Quotation.rfq_id == Rfq.id)
            .where(Rfq.buyer_company_id == member, Rfq.status == "open", Quotation.status.in_(("sent", "revised")))
        )
    ).scalar_one()
    return UnreadOut(notifications=int(notifications), threads=threads, rfqs_awaiting=int(awaiting))

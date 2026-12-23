"""What a signed-in reader does with listings: save, compare, report, count a view, open a document (doc section 6)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import delete, func, insert, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from saudaro_api import audit, ratelimit
from saudaro_api.access import DetailViewer, ListViewer, throttle_subject
from saudaro_api.accounts import write_audit
from saudaro_api.deps import DbSession, SignedIn, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import CompanyMember
from saudaro_api.models_chat import Message, Thread
from saudaro_api.models_m2 import (
    CompareItem,
    CompareSet,
    ProductDocument,
    PublicProduct,
    PublicStore,
    Report,
    Review,
    SavedProduct,
    SavedStore,
    StoreDailyStat,
)
from saudaro_api.presenters import product_card, store_card
from saudaro_api.routers.browse import public_product_row
from saudaro_api.schemas_m2 import CompareIn, ProductPage, ReportIn, StorePage
from saudaro_api.storage import PRIVATE_BUCKET, SIGNED_LINK_SECONDS, StorageUnavailable

router = APIRouter(prefix="/v1", tags=["engage"])

SAVE_LIMIT = 200
COMPARE_LIMIT = 4
BOT_WORDS = ("bot", "crawler", "spider", "slurp", "preview", "headless")
VIEW_ONCE_PER_DAY = ratelimit.Limit("view_once", 1, 86400)


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def _uuid_or_404(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise not_found() from None


# ------------------------------------------------------------------ saved stores
async def _store_by_slug(session: DbSession, slug: str) -> Any:
    row = (await session.execute(select(PublicStore.c.company_id).where(PublicStore.c.slug == slug))).first()
    if row is None:
        raise not_found()
    return row.company_id


@router.get("/me/saved/stores", response_model=StorePage)
async def saved_stores(user: SignedIn, svc: Svc, session: DbSession) -> StorePage:
    rows = (
        await session.execute(
            select(*PublicStore.c, PublicStore.c.company_id.label("rid"))
            .join(SavedStore, SavedStore.company_id == PublicStore.c.company_id)
            .where(SavedStore.user_id == user.id)
            .order_by(SavedStore.created_at.desc())
            .limit(SAVE_LIMIT)
        )
    ).all()
    return StorePage(items=[store_card(_WithRates(r), svc.storage) for r in rows])


class _WithRates:
    """Saved lists show cards without the stats join: rates stay empty here."""

    def __init__(self, row: Any) -> None:
        self._row = row
        self.response_rate = None
        self.on_time_rate = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._row, name)


@router.put("/me/saved/stores/{slug}", status_code=204)
async def save_store(slug: str, user: SignedIn, session: DbSession) -> None:
    company_id = await _store_by_slug(session, slug)
    count = (await session.execute(select(func.count()).where(SavedStore.user_id == user.id))).scalar_one()
    already = (
        await session.execute(
            select(SavedStore.user_id).where(SavedStore.user_id == user.id, SavedStore.company_id == company_id)
        )
    ).first()
    if already is None:
        if count >= SAVE_LIMIT:
            raise AppError("SAVE_LIMIT_REACHED", "You can save up to 200 stores.", 409)
        await session.execute(insert(SavedStore).values(user_id=user.id, company_id=company_id))
        await _bump(session, company_id, saves=1)


@router.delete("/me/saved/stores/{slug}", status_code=204)
async def unsave_store(slug: str, user: SignedIn, session: DbSession) -> None:
    company_id = await _store_by_slug(session, slug)
    await session.execute(delete(SavedStore).where(SavedStore.user_id == user.id, SavedStore.company_id == company_id))


# ------------------------------------------------------------------ saved products
@router.get("/me/saved/products", response_model=ProductPage)
async def saved_products(user: SignedIn, svc: Svc, session: DbSession) -> ProductPage:
    rows = (
        await session.execute(
            select(*PublicProduct.c)
            .join(SavedProduct, SavedProduct.product_id == PublicProduct.c.id)
            .where(SavedProduct.user_id == user.id)
            .order_by(SavedProduct.created_at.desc())
            .limit(SAVE_LIMIT)
        )
    ).all()
    return ProductPage(items=[product_card(r, svc.storage) for r in rows])


@router.put("/me/saved/products/{product_id}", status_code=204)
async def save_product(product_id: str, user: SignedIn, session: DbSession) -> None:
    pid = _uuid_or_404(product_id)
    row = (await session.execute(select(PublicProduct.c.company_id).where(PublicProduct.c.id == pid))).first()
    if row is None:
        raise not_found()
    already = (
        await session.execute(
            select(SavedProduct.user_id).where(SavedProduct.user_id == user.id, SavedProduct.product_id == pid)
        )
    ).first()
    if already is None:
        count = (await session.execute(select(func.count()).where(SavedProduct.user_id == user.id))).scalar_one()
        if count >= SAVE_LIMIT:
            raise AppError("SAVE_LIMIT_REACHED", "You can save up to 200 products.", 409)
        await session.execute(insert(SavedProduct).values(user_id=user.id, product_id=pid))
        await _bump(session, row.company_id, saves=1)


@router.delete("/me/saved/products/{product_id}", status_code=204)
async def unsave_product(product_id: str, user: SignedIn, session: DbSession) -> None:
    pid = _uuid_or_404(product_id)
    await session.execute(delete(SavedProduct).where(SavedProduct.user_id == user.id, SavedProduct.product_id == pid))


async def _bump(session: DbSession, company_id: str, *, views: int = 0, saves: int = 0, compare_adds: int = 0) -> None:
    stmt = pg_insert(StoreDailyStat).values(
        company_id=company_id, day=func.current_date(), views=views, saves=saves, compare_adds=compare_adds
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[StoreDailyStat.company_id, StoreDailyStat.day],
            set_={
                "views": StoreDailyStat.views + views,
                "saves": StoreDailyStat.saves + saves,
                "compare_adds": StoreDailyStat.compare_adds + compare_adds,
            },
        )
    )


# ------------------------------------------------------------------ compare (up to 4 stores)
async def _compare_view(session: DbSession, user_id: str) -> dict[str, Any]:
    set_id = (await session.execute(select(CompareSet.id).where(CompareSet.user_id == user_id))).scalar_one_or_none()
    if set_id is None:
        return {"stores": []}
    rows = (
        await session.execute(
            select(PublicStore.c.slug, PublicStore.c.display_name, PublicStore.c.country, PublicStore.c.level)
            .join(CompareItem, CompareItem.company_id == PublicStore.c.company_id)
            .where(CompareItem.compare_set_id == set_id)
            .order_by(CompareItem.position)
        )
    ).all()
    return {"stores": [{"slug": r.slug, "name": r.display_name, "country": r.country, "level": r.level} for r in rows]}


@router.get("/me/compare")
async def get_compare(user: SignedIn, session: DbSession) -> dict[str, Any]:
    return await _compare_view(session, user.id)


@router.put("/me/compare")
async def put_compare(body: CompareIn, user: SignedIn, session: DbSession) -> dict[str, Any]:
    """The whole list is replaced in one go. Stores that are not public are skipped quietly."""
    slugs = list(dict.fromkeys(body.store_ids))
    if len(slugs) > COMPARE_LIMIT:
        raise AppError("COMPARE_LIMIT", "You can compare up to 4 stores.", 422)
    found = dict(
        (
            await session.execute(
                select(PublicStore.c.slug, PublicStore.c.company_id).where(PublicStore.c.slug.in_(slugs))
            )
        ).all()
    )
    set_id = (await session.execute(select(CompareSet.id).where(CompareSet.user_id == user.id))).scalar_one_or_none()
    if set_id is None:
        set_id = (
            await session.execute(insert(CompareSet).values(user_id=user.id).returning(CompareSet.id))
        ).scalar_one()
    before = set(
        (await session.execute(select(CompareItem.company_id).where(CompareItem.compare_set_id == set_id))).scalars()
    )
    await session.execute(delete(CompareItem).where(CompareItem.compare_set_id == set_id))
    position = 0
    for slug in slugs:
        if slug not in found:
            continue
        await session.execute(
            insert(CompareItem).values(compare_set_id=set_id, company_id=found[slug], position=position)
        )
        position += 1
        if found[slug] not in before:
            await _bump(session, found[slug], compare_adds=1)
    return await _compare_view(session, user.id)


@router.delete("/me/compare", status_code=204)
async def clear_compare(user: SignedIn, session: DbSession) -> None:
    await session.execute(
        delete(CompareItem).where(
            CompareItem.compare_set_id.in_(select(CompareSet.id).where(CompareSet.user_id == user.id))
        )
    )


# ------------------------------------------------------------------ reports
async def _own_thread_target(session: DbSession, user_id: str, kind: str, target: str) -> Any:
    """A thread or message can be reported only by a member of one of its two companies."""
    mine = select(CompanyMember.company_id).where(CompanyMember.user_id == user_id, CompanyMember.status == "active")
    member_of = or_(Thread.buyer_company_id.in_(mine), Thread.seller_company_id.in_(mine))
    if kind == "thread":
        return (await session.execute(select(Thread.id).where(Thread.id == target, member_of))).first()
    return (
        await session.execute(
            select(Message.id).join(Thread, Thread.id == Message.thread_id).where(Message.ref == target, member_of)
        )
    ).first()


@router.post("/reports", status_code=201)
async def report(body: ReportIn, request: Request, user: SignedIn, svc: Svc, session: DbSession) -> dict[str, str]:
    await throttle_subject(svc, ratelimit.REPORTS_PER_USER, user.id)
    target = _uuid_or_404(body.target_id)
    table = {"product": PublicProduct.c.id, "store": PublicStore.c.company_id}
    if body.target_type in ("thread", "message"):
        known = await _own_thread_target(session, user.id, body.target_type, target)
    elif body.target_type == "review":
        known = (
            await session.execute(select(Review.id).where(Review.id == target, Review.status == "visible"))
        ).first()
    else:
        known = (
            await session.execute(select(table[body.target_type]).where(table[body.target_type] == target))
        ).first()
    if known is None:
        raise not_found()
    open_one = (
        await session.execute(
            select(Report.id).where(
                Report.reporter_id == user.id,
                Report.target_type == body.target_type,
                Report.target_id == target,
                Report.status == "open",
            )
        )
    ).first()
    if open_one is not None:
        raise AppError("ALREADY_REPORTED", "You have already reported this. We are looking at it.", 409)
    await session.execute(
        insert(Report).values(
            reporter_id=user.id, target_type=body.target_type, target_id=target, reason=body.reason, note=body.note
        )
    )
    return {"status": "received"}


# ------------------------------------------------------------------ views
@router.post("/products/{store_slug}/{product_slug}/view", status_code=204)
async def count_view(
    store_slug: str, product_slug: str, request: Request, viewer: DetailViewer, svc: Svc, session: DbSession
) -> None:
    """One view per reader per product per day. Crawlers are not counted; a repeat is ignored without an error."""
    row = await public_product_row(session, store_slug, product_slug)
    agent = request.headers.get("user-agent", "").lower()
    if any(word in agent for word in BOT_WORDS):
        return
    await throttle_subject(
        svc, ratelimit.VIEWS_USER if viewer.is_authenticated else ratelimit.VIEWS_GUEST, viewer.subject
    )
    if await ratelimit.hit(session, VIEW_ONCE_PER_DAY, f"{viewer.subject}:{row.id}") is not None:
        return
    await session.execute(text("UPDATE app.products SET view_count = view_count + 1 WHERE id = :p"), {"p": row.id})
    await _bump(session, row.company_id, views=1)


# ------------------------------------------------------------------ document links
@router.post("/products/{store_slug}/{product_slug}/documents/{document_id}/link")
async def document_link(
    store_slug: str,
    product_slug: str,
    document_id: str,
    request: Request,
    viewer: ListViewer,
    user: SignedIn,
    svc: Svc,
    session: DbSession,
) -> dict[str, Any]:
    """A link that works for 60 seconds. The file itself is never public."""
    row = await public_product_row(session, store_slug, product_slug)
    doc = (
        await session.execute(
            select(ProductDocument).where(
                ProductDocument.id == _uuid_or_404(document_id), ProductDocument.product_id == row.id
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise not_found()
    if not viewer.can_open(doc.access):
        raise AppError("DOCUMENT_RESTRICTED", "This document is open to verified importers only.", 403)
    await throttle_subject(svc, ratelimit.DOCUMENT_LINK_PER_USER, user.id)
    try:
        url = await svc.storage.signed_url(PRIVATE_BUCKET, doc.file_path, SIGNED_LINK_SECONDS)
    except StorageUnavailable as exc:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from exc
    await write_audit(
        session,
        request,
        audit.DOCUMENT_LINK_CREATED,
        actor=user.id,
        company_id=viewer.company_id,
        metadata={"document_id": doc.id, "product_id": row.id},
    )
    return {"url": url, "expires_in": SIGNED_LINK_SECONDS, "issued_at": datetime.now(UTC)}

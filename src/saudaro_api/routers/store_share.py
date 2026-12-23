"""Share my store: link, QR code, visit counts and the public share card (docs/backend-module5.md 5.9 and 6.5).

A visit is counted once a day per visitor from a keyed hash of the day, the address and the browser. The address
itself is never stored, and bots and the store's own people are skipped."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import quote

import segno
from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from saudaro_api import ratelimit
from saudaro_api.access import StoreAdmin, StoreAny, throttle_subject
from saudaro_api.deps import DbSession, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.models_m2 import PublicStore, StoreStats
from saudaro_api.models_m5 import StoreShareSettings, StoreVisitDaily, VisitSeen
from saudaro_api.rfq_core import not_found
from saudaro_api.schemas_m5 import ShareSettingsIn, VisitIn
from saudaro_api.security import keyed_hash
from saudaro_api.textutil import clean_text

router = APIRouter(prefix="/v1", tags=["sharing"])
SOURCES = {"wa": "whatsapp", "li": "linkedin", "em": "email", "fb": "facebook", "qr": "qr", "w": "widget"}
BOTS = ("bot", "spider", "crawl", "slurp", "preview", "facebookexternalhit", "headless", "curl", "python-requests")
MIN_DEALS_SHOWN = 5
MAX_DAYS = 90


async def _live_store(session: DbSession, company_id: str) -> Any:
    row = (await session.execute(select(*PublicStore.c).where(PublicStore.c.company_id == company_id))).first()
    if row is None:
        raise AppError("STORE_NOT_LIVE", "Your store must be published and verified before you can share it.", 409)
    return row


def _settings_out(row: StoreShareSettings | None, store: Any) -> dict[str, Any]:
    return {
        "share_title": row.share_title if row else None, "share_text": row.share_text if row else None,
        "button_text": (row.button_text if row else None) or "Request a quote",
        "button_color": row.button_color if row else "brand", "store_name": store.display_name,
    }  # fmt: skip


def _links(svc: Svc, slug: str, title: str, text: str | None) -> dict[str, str]:
    base = f"{str(svc.settings.app_base_url).rstrip('/')}/stores/{slug}"
    message = f"{text or title} {base}"
    return {
        "url": base, "whatsapp": f"https://wa.me/?text={quote(message + '?src=wa')}",
        "linkedin": f"https://www.linkedin.com/sharing/share-offsite/?url={quote(base + '?src=li')}",
        "email": f"mailto:?subject={quote(title)}&body={quote(message + '?src=em')}",
        "facebook": f"https://www.facebook.com/sharer/sharer.php?u={quote(base + '?src=fb')}",
        "qr_url": f"{base}?src=qr",
    }  # fmt: skip


@router.get("/stores/me/share")
async def get_share(member: StoreAny, session: DbSession, svc: Svc) -> dict[str, Any]:
    store = await _live_store(session, member.company_id)
    row = (
        await session.execute(select(StoreShareSettings).where(StoreShareSettings.store_id == member.company_id))
    ).scalar_one_or_none()
    out = _settings_out(row, store)
    return {
        **out,
        "slug": store.slug,
        "links": _links(svc, store.slug, out["share_title"] or store.display_name, out["share_text"]),
    }


@router.put("/stores/me/share")
async def put_share(body: ShareSettingsIn, member: StoreAdmin, session: DbSession, svc: Svc) -> dict[str, Any]:
    await _live_store(session, member.company_id)
    row = (
        await session.execute(select(StoreShareSettings).where(StoreShareSettings.store_id == member.company_id))
    ).scalar_one_or_none()
    if row is None:
        row = StoreShareSettings(store_id=member.company_id)
        session.add(row)
    for name in ("share_title", "share_text", "button_text", "button_color"):
        setattr(row, name, getattr(body, name))
    row.updated_at = datetime.now(UTC)
    await session.flush()
    return await get_share(member, session, svc)


async def _qr(member: StoreAny, session: DbSession, svc: Svc) -> segno.QRCode:
    store = await _live_store(session, member.company_id)
    return segno.make(_links(svc, store.slug, store.display_name, None)["qr_url"], error="m")


@router.get("/stores/me/share/qr.svg")
async def qr_svg(member: StoreAny, session: DbSession, svc: Svc) -> Response:
    import io

    out = io.BytesIO()
    (await _qr(member, session, svc)).save(out, kind="svg", scale=8, border=2)
    return Response(out.getvalue(), media_type="image/svg+xml", headers={"Content-Disposition": "inline"})


@router.get("/stores/me/share/qr.png")
async def qr_png(member: StoreAny, session: DbSession, svc: Svc) -> Response:
    import io

    out = io.BytesIO()
    (await _qr(member, session, svc)).save(out, kind="png", scale=10, border=2)
    return Response(out.getvalue(), media_type="image/png", headers={"Content-Disposition": "inline"})


@router.get("/stores/me/share/stats")
async def stats(
    member: StoreAny, session: DbSession, days: Annotated[int, Query(ge=1, le=MAX_DAYS)] = 30
) -> dict[str, Any]:
    since = datetime.now(UTC).date() - timedelta(days=days - 1)
    rows = (
        await session.execute(
            select(StoreVisitDaily.day, StoreVisitDaily.source, StoreVisitDaily.views)
            .where(StoreVisitDaily.store_id == member.company_id, StoreVisitDaily.day >= since)
            .order_by(StoreVisitDaily.day)
        )
    ).all()
    per_day: dict[date, int] = {}
    per_source: dict[str, int] = {}
    for day, source, views in rows:
        per_day[day] = per_day.get(day, 0) + views
        per_source[source] = per_source.get(source, 0) + views
    return {
        "days": days, "total": sum(per_source.values()),
        "by_day": [{"day": str(since + timedelta(days=i)), "views": per_day.get(since + timedelta(days=i), 0)} for i in range(days)],
        "by_source": [{"source": k, "views": v} for k, v in sorted(per_source.items(), key=lambda kv: -kv[1])],
    }  # fmt: skip


# ------------------------------------------------------------------ public
@router.post("/public/stores/{slug}/view", status_code=204)
async def beacon(slug: str, request: Request, session: DbSession, svc: Svc, body: VisitIn | None = None) -> Response:
    """Always 204, whatever happened: the page never learns whether the visit was counted."""
    agent = request.headers.get("user-agent", "")
    if not agent or any(b in agent.lower() for b in BOTS) or len(slug) > 100:
        return Response(status_code=204)
    store = (await session.execute(select(PublicStore.c.company_id).where(PublicStore.c.slug == slug))).first()
    if store is None:
        return Response(status_code=204)
    company_id = str(store[0])
    try:
        await throttle_subject(svc, ratelimit.VISIT_BEACON, company_id)
    except AppError:
        return Response(status_code=204)
    if await _is_own_member(request, session, company_id):
        return Response(status_code=204)
    today = datetime.now(UTC).date()
    visitor = keyed_hash(svc.settings.hash_secret, str(today), client_ip(request) or "", agent[:200], company_id)
    fresh = (
        await session.execute(
            pg_insert(VisitSeen)
            .values(day_hash=visitor, store_id=company_id, day=today)
            .on_conflict_do_nothing()
            .returning(VisitSeen.day_hash)
        )
    ).first()
    if fresh is not None:
        source = SOURCES.get(body.src if body and body.src else "", "other" if body and body.src else "direct")
        await session.execute(
            pg_insert(StoreVisitDaily)
            .values(store_id=company_id, day=today, source=source, views=1)
            .on_conflict_do_update(
                index_elements=[StoreVisitDaily.store_id, StoreVisitDaily.day, StoreVisitDaily.source],
                set_={"views": StoreVisitDaily.views + 1},
            )
        )
    return Response(status_code=204)


async def _is_own_member(request: Request, session: DbSession, company_id: str) -> bool:
    from saudaro_api.access import _token_user
    from saudaro_api.models import CompanyMember

    user = await _token_user(request)
    if user is None:
        return False
    return (
        await session.execute(
            select(CompanyMember.user_id).where(
                CompanyMember.company_id == company_id, CompanyMember.user_id == user.id
            )
        )
    ).first() is not None


@router.get("/public/stores/{slug}/share-card")
async def share_card(slug: str, session: DbSession, svc: Svc, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    store = (await session.execute(select(*PublicStore.c).where(PublicStore.c.slug == slug))).first()
    if store is None:
        raise not_found()
    row = (
        await session.execute(select(StoreShareSettings).where(StoreShareSettings.store_id == store.company_id))
    ).scalar_one_or_none()
    stats_row = (
        await session.execute(select(StoreStats).where(StoreStats.company_id == store.company_id))
    ).scalar_one_or_none()
    deals = stats_row.deals_completed if stats_row else None
    shown = deals is not None and deals >= MIN_DEALS_SHOWN  # a handful of deals says too little (conflict 10)
    return {
        **_settings_out(row, store), "slug": store.slug, "country": store.country, "city": store.city, "level": store.level,
        "product_count": int(store.product_count or 0), "about": clean_text(store.about or "")[:200] or None,
        "deals_completed": deals if shown else None, "on_time_rate": str(stats_row.on_time_rate) if shown and stats_row and stats_row.on_time_rate is not None else None,
        "quote_url": f"{str(svc.settings.app_base_url).rstrip('/')}/stores/{store.slug}",
    }  # fmt: skip

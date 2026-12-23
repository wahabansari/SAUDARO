"""`GET /v1/stream`: Server-Sent Events for open screens (doc section 2).

One stream per browser tab, three per user. The stream ends with a `reauth` event before the access token would
expire; a heartbeat comment every 20 seconds keeps proxies open. After a drop the browser reconnects with
`Last-Event-ID` and gets every thread event it missed, read back from `thread_events`.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import func, or_, select, update
from sse_starlette import EventSourceResponse, ServerSentEvent

from saudaro_api.deps import SignedIn, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import CompanyMember
from saudaro_api.models_chat import Thread, ThreadEvent, ThreadMember
from saudaro_api.realtime import Hub

router = APIRouter(prefix="/v1", tags=["stream"])
REPLAY_LIMIT = 500
PRESENCE_EVERY = 60
EVENT_NAMES = {
    "message": "message.new",
    "read": "thread.read",
    "offer": "offer.updated",
    "sample": "sample.updated",
    "member_joined": "presence",
}


def _event(name: str, data: dict[str, Any], event_id: int | None = None) -> ServerSentEvent:
    return ServerSentEvent(data=json.dumps(data), event=name, id=str(event_id) if event_id else None)


@router.get("/stream")
async def stream(request: Request, user: SignedIn, svc: Svc) -> EventSourceResponse:
    hub: Hub = request.app.state.hub
    async with svc.db.sessionmaker() as session:
        company_id = (
            await session.execute(
                select(CompanyMember.company_id).where(
                    CompanyMember.user_id == user.id, CompanyMember.status == "active"
                )
            )
        ).scalar_one_or_none()
    if company_id is None:
        raise AppError("FORBIDDEN", "You do not belong to a company.", 403)
    refused = hub.can_accept(user.id)
    if refused == "full":
        raise AppError("STREAM_BUSY", "Live updates are busy. Try again in a moment.", 503, extra={"retry_after": 10})
    if refused == "user":
        raise AppError("STREAM_LIMIT", "You have too many tabs open.", 429, extra={"retry_after": 30})
    raw = request.headers.get("last-event-id", "")
    last_id = int(raw) if raw.isdigit() and int(raw) < 2**62 else None
    sub = hub.add(user.id, company_id)
    max_seconds = svc.settings.stream_max_seconds

    async def replay(since: int) -> AsyncIterator[ServerSentEvent]:
        async with svc.db.sessionmaker() as session:
            rows = (
                (
                    await session.execute(
                        select(ThreadEvent)
                        .join(Thread, Thread.id == ThreadEvent.thread_id)
                        .where(
                            ThreadEvent.id > since,
                            or_(Thread.buyer_company_id == company_id, Thread.seller_company_id == company_id),
                        )
                        .order_by(ThreadEvent.id)
                        .limit(REPLAY_LIMIT)
                    )
                )
                .scalars()
                .all()
            )
        for r in rows:
            yield _event(EVENT_NAMES.get(r.kind, r.kind), dict(r.data), r.id)

    async def touch() -> None:
        async with svc.db.sessionmaker() as session, session.begin():
            await session.execute(
                update(ThreadMember).where(ThreadMember.user_id == user.id).values(last_seen_at=func.now())
            )

    async def generate() -> AsyncIterator[ServerSentEvent]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_seconds
        seen_up_to = last_id or 0
        try:
            await touch()
            if last_id is not None:
                async for ev in replay(last_id):
                    seen_up_to = max(seen_up_to, int(ev.id or 0))
                    yield ev
            next_presence = loop.time() + PRESENCE_EVERY
            while not sub.overflowed:
                left = deadline - loop.time()
                if left <= 0:
                    yield _event("reauth", {})
                    return
                if await request.is_disconnected():
                    return
                try:
                    payload = await asyncio.wait_for(sub.queue.get(), timeout=min(left, 5.0))
                except TimeoutError:
                    if loop.time() >= next_presence:
                        next_presence = loop.time() + PRESENCE_EVERY
                        with contextlib.suppress(Exception):
                            await touch()
                    continue
                eid = payload.get("i")
                if eid and eid <= seen_up_to:
                    continue  # already sent by the replay
                yield _event(str(payload["e"]), dict(payload.get("d") or {}), eid)
        finally:
            hub.remove(sub)

    return EventSourceResponse(generate(), ping=20, headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

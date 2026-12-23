"""Live events for open screens: Postgres NOTIFY in, Server-Sent Events out (doc section 2).

Rows are written first; an event only says "look at this id". Payloads never hold message text, prices or contact data.
Each API instance keeps one LISTEN connection and fans events out to bounded per-user queues; a slow client whose
queue fills is dropped and catches up with `Last-Event-ID` (thread events are rows in `thread_events`).
"""

import asyncio
import contextlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.logging import get_logger
from saudaro_api.models_chat import ThreadEvent

log = get_logger(__name__)

CHANNEL = "sd_events"
QUEUE_SIZE = 100
MAX_STREAMS = 2000
MAX_PER_USER = 3
TYPING_TTL = 5


@dataclass(eq=False)
class Subscriber:
    user_id: str
    company_id: str
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))
    overflowed: bool = False


class Hub:
    """The set of open streams of this instance."""

    def __init__(self) -> None:
        self._subs: set[Subscriber] = set()
        self._task: asyncio.Task[None] | None = None
        self.connected = False

    @property
    def count(self) -> int:
        return len(self._subs)

    def can_accept(self, user_id: str) -> str | None:
        """None if a new stream may open, else why not ('full' or 'user')."""
        if len(self._subs) >= MAX_STREAMS:
            return "full"
        return "user" if sum(1 for s in self._subs if s.user_id == user_id) >= MAX_PER_USER else None

    def add(self, user_id: str, company_id: str) -> Subscriber:
        sub = Subscriber(user_id, company_id)
        self._subs.add(sub)
        return sub

    def remove(self, sub: Subscriber) -> None:
        self._subs.discard(sub)

    def dispatch(self, payload: dict[str, Any]) -> None:
        users = payload.get("u") or []
        companies = payload.get("c") or []
        skip = payload.get("x")
        for sub in list(self._subs):
            if skip and sub.user_id == skip:
                continue
            if users:
                if sub.user_id not in users:
                    continue
            elif sub.company_id not in companies:
                continue
            try:
                sub.queue.put_nowait(payload)
            except asyncio.QueueFull:
                sub.overflowed = True  # the stream ends; the browser reconnects and replays

    # -- the LISTEN connection
    def start(self, dsn: str) -> None:
        self._task = asyncio.create_task(self._listen(dsn))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task

    def _on_notify(self, _conn: Any, _pid: int, _channel: str, payload: str) -> None:
        try:
            data = json.loads(payload)
        except ValueError:
            return
        if isinstance(data, dict):
            self.dispatch(data)

    async def _listen(self, dsn: str) -> None:
        delay = 1.0
        while True:
            conn: asyncpg.Connection | None = None
            try:
                conn = await asyncpg.connect(dsn)
                await conn.add_listener(CHANNEL, self._on_notify)
                self.connected = True
                delay = 1.0
                while not conn.is_closed():
                    await asyncio.sleep(5)
                    await conn.execute("SELECT 1")  # a dead connection raises here and is rebuilt
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("realtime_listen_failed", error=type(exc).__name__)
            finally:
                self.connected = False
                if conn is not None:
                    with contextlib.suppress(Exception):
                        await conn.close()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30.0)


def asyncpg_dsn(url: str) -> str:
    """SQLAlchemy's `postgresql+asyncpg://` address as a plain asyncpg address."""
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def notify_event(
    session: AsyncSession,
    event: str,
    *,
    companies: Iterable[str] = (),
    users: Iterable[str] = (),
    event_id: int | None = None,
    skip_user: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """`pg_notify` inside the caller's transaction: it is delivered only if that transaction commits."""
    payload = {"e": event, "i": event_id, "c": list(companies), "u": list(users), "x": skip_user, "d": data or {}}
    await session.execute(
        text("SELECT pg_notify(:channel, :payload)"), {"channel": CHANNEL, "payload": json.dumps(payload)}
    )


async def thread_event(
    session: AsyncSession,
    thread_id: str,
    kind: str,
    event: str,
    companies: Iterable[str],
    data: dict[str, Any],
    *,
    skip_user: str | None = None,
) -> int:
    """Records a replayable event and announces it. `data` carries ids only."""
    row = ThreadEvent(thread_id=thread_id, kind=kind, data={"thread_id": thread_id, **data})
    session.add(row)
    await session.flush()
    await notify_event(
        session, event, companies=companies, event_id=row.id, skip_user=skip_user, data={"thread_id": thread_id, **data}
    )
    return row.id

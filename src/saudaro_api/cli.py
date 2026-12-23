"""Staff and deploy commands (docs/backend-module6.md sections 4.3, 5.5 and 7). Run as `python -m saudaro_api.cli ...`.

content sync [--prune] [--only KIND ...]   copy content/ and data/ into the database (run at every deploy)
content verify                             list file types whose files differ from the last good sync
fx refresh                                 fetch today's exchange rates now
support set-status REF STATUS              move a support ticket (new, open, waiting, closed)
help misses [--limit N]                    searches that found nothing, most frequent first
"""

import argparse
import asyncio
import sys
from pathlib import Path

import httpx
from sqlalchemy import select, update

from saudaro_api.config import get_settings
from saudaro_api.content_sync import ContentError, sync, verify
from saudaro_api.db.session import Database
from saudaro_api.jobs.fx_refresh import FxError, refresh
from saudaro_api.logging import configure_logging
from saudaro_api.models_m6 import HelpSearchMiss, SupportTicket

TICKET_STATUSES = ("new", "open", "waiting", "closed")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="saudaro_api.cli")
    top = root.add_subparsers(dest="group", required=True)
    content = top.add_parser("content").add_subparsers(dest="action", required=True)
    s = content.add_parser("sync")
    s.add_argument("--prune", action="store_true", help="delete rows that are no longer in the files")
    s.add_argument("--only", nargs="*", default=None, help="only these file types")
    content.add_parser("verify")
    fx = top.add_parser("fx").add_subparsers(dest="action", required=True)
    fx.add_parser("refresh")
    support = top.add_parser("support").add_subparsers(dest="action", required=True)
    st = support.add_parser("set-status")
    st.add_argument("ref")
    st.add_argument("status", choices=TICKET_STATUSES)
    help_ = top.add_parser("help").add_subparsers(dest="action", required=True)
    m = help_.add_parser("misses")
    m.add_argument("--limit", type=int, default=30)
    return root


async def run(args: argparse.Namespace, database: Database) -> int:
    settings = get_settings()
    if args.group == "content" and args.action == "sync":
        try:
            reports = await sync(
                database, Path(settings.content_dir), prune=args.prune, only=set(args.only) if args.only else None
            )
        except ContentError as exc:
            print(f"content sync stopped: {exc}", file=sys.stderr)
            return 1
        for r in reports:
            print(
                f"{r.kind:18} added={r.added} changed={r.changed} removed={r.removed} missing_from_files={len(r.missing)}"
            )
            for name in r.missing[:20]:
                print(f"    not in files: {name}")
        return 0
    if args.group == "content" and args.action == "verify":
        stale = await verify(database, Path(settings.content_dir))
        print("in sync" if not stale else "out of sync: " + ", ".join(stale))
        return 0 if not stale else 1
    if args.group == "fx":
        async with httpx.AsyncClient() as client:
            try:
                print(f"stored {await refresh(database, client, settings)} rates")
            except FxError as exc:
                print(f"rates rejected, old rates kept: {exc}", file=sys.stderr)
                return 1
        return 0
    if args.group == "support":
        async with database.sessionmaker() as session, session.begin():
            done = await session.execute(
                update(SupportTicket).where(SupportTicket.ref == args.ref).values(status=args.status)
            )
        print("updated" if done.rowcount else "no such ticket")  # type: ignore[attr-defined]
        return 0 if done.rowcount else 1  # type: ignore[attr-defined]
    async with database.sessionmaker() as session:
        rows = (
            await session.execute(select(HelpSearchMiss).order_by(HelpSearchMiss.count.desc()).limit(args.limit))
        ).scalars()
        for row in rows:
            print(f"{row.count:6}  {row.last_seen}  {row.norm_query}")
    return 0


async def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = parser().parse_args(argv)
    settings = get_settings()
    database = Database(settings.database_url.get_secret_value())
    try:
        return await run(args, database)
    finally:
        await database.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

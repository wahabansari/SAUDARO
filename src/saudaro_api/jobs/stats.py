"""Nightly job: rebuild each store's public numbers from completed deals and reviews. Safe to run twice.

Run as `python -m saudaro_api.jobs.stats`. The work is one database function, so it is one transaction.
"""

import asyncio

from sqlalchemy import text

from saudaro_api.config import get_settings
from saudaro_api.db.session import Database
from saudaro_api.logging import configure_logging, get_logger

log = get_logger(__name__)


async def run(database: Database) -> int:
    async with database.sessionmaker() as session, session.begin():
        return int((await session.execute(text("SELECT app.rebuild_store_stats()"))).scalar_one())


async def main() -> None:
    configure_logging()
    database = Database(get_settings().database_url.get_secret_value())
    try:
        log.info("stats_job_done", stores=await run(database))
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

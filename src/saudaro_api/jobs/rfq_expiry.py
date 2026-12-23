"""Every 10 minutes: close RFQs whose deadline has passed and expire quotations that ran out of validity.

Run as `python -m saudaro_api.jobs.rfq_expiry`. It takes a Postgres advisory lock by name, so two overlapping runs
cannot work on the same rows, and running it twice in a row changes nothing the second time.
"""

import asyncio

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models_m3 import Quotation, Rfq
from saudaro_api.notify import notify
from saudaro_api.rfq_core import add_event, quote_count

log = get_logger(__name__)
LOCK_NAME = "expire_rfqs"


async def expire_rfqs(database: Database) -> int:
    """Returns how many RFQs were expired."""
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session):
            return 0
        due = (
            await session.execute(
                select(Rfq.id, Rfq.buyer_company_id)
                .where(Rfq.status == "open", Rfq.quotes_due_at < func.now())
                .with_for_update(skip_locked=True)
            )
        ).all()
        for rfq_id, buyer in due:
            await session.execute(update(Rfq).where(Rfq.id == rfq_id).values(status="expired", closed_at=func.now()))
            await session.execute(
                update(Quotation)
                .where(Quotation.rfq_id == rfq_id, Quotation.status.in_(("sent", "revised")))
                .values(status="expired")
            )
            await add_event(session, rfq_id, "expired", None, {"quotes": await quote_count(session, rfq_id)})
            await notify(session, [buyer], "rfq.expired", {"rfq_id": rfq_id})
        # A quotation whose own validity ran out is expired even while its RFQ is still open.
        await session.execute(
            update(Quotation)
            .where(Quotation.status.in_(("sent", "revised")), Quotation.valid_until < func.now())
            .values(status="expired")
        )
        return len(due)


async def _locked(session: AsyncSession) -> bool:
    got = await session.execute(text("SELECT pg_try_advisory_xact_lock(hashtext(:name))"), {"name": LOCK_NAME})
    return bool(got.scalar_one())


async def main(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    configure_logging()
    database = Database(settings.database_url.get_secret_value())
    try:
        changed = await expire_rfqs(database)
        log.info("rfq_expiry_done", expired=changed)
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

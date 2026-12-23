"""Daily job: fetch rates (USD base) and store the 8 supported currencies. Run as `python -m saudaro_api.jobs.fx_refresh`."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models import FxRate
from saudaro_api.models_m6 import FxHistory
from saudaro_api.schemas import CURRENCIES

log = get_logger(__name__)
SOURCE = "open.er-api.com"
MAX_JUMP = Decimal("0.15")  # a currency that moves more than 15% in a day is treated as a bad answer
AED_PEG = Decimal("3.6725")
AED_TOLERANCE = Decimal("0.01")


class FxError(Exception):
    pass


async def fetch_rates(client: httpx.AsyncClient, url: str) -> dict[str, float]:
    response = await client.get(url, timeout=15.0)
    response.raise_for_status()
    data = response.json()
    rates = data.get("rates") or {}
    result: dict[str, float] = {}
    for code in CURRENCIES:
        value = rates.get(code)
        if not isinstance(value, int | float) or isinstance(value, bool) or value <= 0:
            raise FxError(f"missing or invalid rate for {code}")  # never store a partial or odd set
        result[code] = float(value)
    return result


def check_rates(rates: dict[str, float], yesterday: dict[str, Decimal]) -> None:
    """The sanity rules of the doc: AED sits within 1% of its peg, and nothing jumps more than 15% in a day."""
    aed = Decimal(str(rates["AED"]))
    if abs(aed - AED_PEG) / AED_PEG > AED_TOLERANCE:
        raise FxError("AED is more than 1% away from 3.6725")
    for code, value in rates.items():
        before = yesterday.get(code)
        if before and before > 0 and abs(Decimal(str(value)) - before) / before > MAX_JUMP:
            raise FxError(f"{code} moved more than 15% since the last day")


async def refresh(database: Database, client: httpx.AsyncClient, settings: Settings) -> int:
    """Stores today's rates. A bad answer keeps yesterday's rates (and raises FxError so the job logs it)."""
    rates = await fetch_rates(client, settings.fx_source_url)
    as_of = datetime.now(UTC)
    today: date = as_of.date()
    async with database.sessionmaker() as session, session.begin():
        last_day = (
            await session.execute(
                select(FxHistory.day).where(FxHistory.day < today).order_by(FxHistory.day.desc()).limit(1)
            )
        ).scalar()
        before: dict[str, Decimal] = {}
        if last_day is not None:
            found = await session.execute(
                select(FxHistory.currency, FxHistory.per_usd).where(FxHistory.day == last_day)
            )
            before = {r.currency: r.per_usd for r in found}
        check_rates(rates, before)
        for code, rate in rates.items():
            if code == "USD":
                continue
            history = pg_insert(FxHistory).values(day=today, currency=code, per_usd=Decimal(str(rate)), source=SOURCE)
            await session.execute(
                history.on_conflict_do_update(
                    index_elements=[FxHistory.day, FxHistory.currency],
                    set_={"per_usd": history.excluded.per_usd, "source": history.excluded.source, "fetched_at": as_of},
                )
            )
        for code, rate in rates.items():
            upsert = pg_insert(FxRate).values(quote=code, rate=rate, as_of=as_of, source=SOURCE)
            await session.execute(
                upsert.on_conflict_do_update(
                    index_elements=[FxRate.quote],
                    set_={
                        "rate": upsert.excluded.rate,
                        "as_of": upsert.excluded.as_of,
                        "source": upsert.excluded.source,
                    },
                )
            )
    return len(rates)


async def main() -> None:
    configure_logging()
    settings = get_settings()
    database = Database(settings.database_url.get_secret_value())
    try:
        async with httpx.AsyncClient() as client:
            count = await refresh(database, client, settings)
        log.info("fx_rates_refreshed", count=count)
    except FxError as exc:
        log.error("fx_rates_rejected", reason=str(exc))  # yesterday's rates stay in use
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

"""Daily job: fetch rates (USD base) and store the 8 supported currencies. Run as `python -m saudaro_api.jobs.fx_refresh`."""

import asyncio
from datetime import UTC, datetime

import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert

from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models import FxRate
from saudaro_api.schemas import CURRENCIES

log = get_logger(__name__)
SOURCE = "open.er-api.com"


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


async def refresh(database: Database, client: httpx.AsyncClient, settings: Settings) -> int:
    rates = await fetch_rates(client, settings.fx_source_url)
    as_of = datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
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
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

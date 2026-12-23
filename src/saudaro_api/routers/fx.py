"""Exchange rates for the currency selector. Public, cached, refreshed once a day by `jobs.fx_refresh`."""

from fastapi import APIRouter, Response
from sqlalchemy import select

from saudaro_api.deps import DbSession
from saudaro_api.models import FxRate
from saudaro_api.schemas import FxOut

router = APIRouter(prefix="/v1", tags=["fx"])


@router.get("/fx-rates", response_model=FxOut)
async def fx_rates(response: Response, session: DbSession) -> FxOut:
    rows = (await session.execute(select(FxRate.quote, FxRate.rate, FxRate.as_of))).all()
    response.headers["Cache-Control"] = "public, max-age=300"
    return FxOut(
        as_of=min((r.as_of for r in rows), default=None),
        rates={r.quote: float(r.rate) for r in sorted(rows, key=lambda r: r.quote)},
    )

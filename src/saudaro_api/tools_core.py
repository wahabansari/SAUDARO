"""Landed cost tool glue for Module 6 (docs/backend-module6.md sections 4.1, 5.2 and 6): loads the reference data for
the pure calculator, counts tool use without keeping who used it, and handles prefill tokens and saved estimates."""

import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import landed_cost as lc
from saudaro_api import reference_core as ref
from saudaro_api.errors import AppError
from saudaro_api.models_m6 import (
    CalcPrefill,
    ContainerType,
    HsCode,
    Incoterm,
    LandedCostEstimate,
    Port,
    TariffCountry,
    TariffRate,
    ToolSeen,
    ToolUsageDaily,
    Unit,
)
from saudaro_api.money import CURRENCIES
from saudaro_api.schemas_m6 import CalcIn, PrefillIn
from saudaro_api.security import keyed_hash, sha256_hex

PREFILL_MINUTES = 60
ESTIMATE_LIMIT = 50
TOOL = "landed-cost"


def _bad(field_name: str, message: str) -> AppError:
    return AppError(
        "VALIDATION_FAILED",
        "Some fields are invalid.",
        422,
        extra={"field_errors": [{"field": field_name, "message": message}]},
    )


async def to_input(session: AsyncSession, data: CalcIn) -> lc.CalcInput:
    """Turns the request into the calculator's input. Weight and container size come from the unit and container tables."""
    unit = (await session.execute(select(Unit).where(Unit.code == data.unit))).scalar_one_or_none()
    payload: Decimal | None = None
    containers = data.containers
    if data.container_type:
        ct = (
            await session.execute(select(ContainerType).where(ContainerType.code == data.container_type))
        ).scalar_one_or_none()
        if ct is None:
            raise _bad("container_type", "Choose a container type from the list.")
        payload = ct.payload_t
    to_tonne = unit.to_tonne if unit else None
    quantity = Decimal(data.quantity)
    if containers is None and payload is not None:
        containers = lc.containers_for(quantity, to_tonne, payload)
    return lc.CalcInput(
        quantity=quantity,
        unit_price=lc.Money(Decimal(data.unit_price.amount), data.unit_price.currency),
        incoterm=data.incoterm,
        show_in=data.show_in,
        freight=lc.Money(Decimal(data.freight.amount), data.freight.currency) if data.freight else None,
        freight_mode=data.freight.mode if data.freight else "total",
        containers=containers,
        insurance_pct=Decimal(data.insurance_pct) if data.insurance_pct is not None else None,
        local_charges=lc.Money(Decimal(data.local_charges.amount), data.local_charges.currency)
        if data.local_charges
        else None,
        duty_pct=Decimal(data.duty_pct) if data.duty_pct is not None else None,
        tax_pct=Decimal(data.tax_pct) if data.tax_pct is not None else None,
        included_transport=Decimal(data.included_transport) if data.included_transport is not None else None,
        unit_to_tonne=to_tonne,
        container_payload_t=payload,
    )


async def _destination(session: AsyncSession, data: CalcIn) -> str | None:
    if data.destination_port:
        port = (
            await session.execute(select(Port.country_code).where(Port.unlocode == data.destination_port))
        ).scalar_one_or_none()
        if port is None:
            raise _bad("destination_port", "Choose a port from the list.")
        return str(port)
    return data.destination_country


async def reference_for(session: AsyncSession, data: CalcIn) -> lc.Reference:
    term = (await session.execute(select(Incoterm).where(Incoterm.code == data.incoterm))).scalar_one_or_none()
    if term is None:
        raise _bad("incoterm", "Choose one of the 11 Incoterms.")
    country_code = await _destination(session, data)
    country: lc.CountryInfo | None = None
    duty: lc.DutyInfo | None = None
    if country_code:
        row = (
            await session.execute(
                select(TariffCountry).where(TariffCountry.country_code == country_code, TariffCountry.active.is_(True))
            )
        ).scalar_one_or_none()
        if row is not None:
            country = lc.CountryInfo(row.country_code, row.valuation_basis, row.tax_label, row.tax_rate, row.checked_on)
            if data.hs_code:
                if (
                    await session.execute(select(HsCode.code6).where(HsCode.code6 == data.hs_code))
                ).scalar_one_or_none() is None:
                    raise ref.hs_not_found()
                rate = (
                    await session.execute(
                        select(TariffRate).where(
                            TariffRate.country_code == country_code, TariffRate.code6 == data.hs_code
                        )
                    )
                ).scalar_one_or_none()
                if rate is not None:
                    duty = lc.DutyInfo(rate.duty_pct, rate.checked_on, rate.rate_note)
    return lc.Reference(term.calc_rule, country_code, country, duty)


async def fx_snapshot(session: AsyncSession, today: date) -> lc.FxSnapshot:
    day, rates = await ref.fx_latest(session)
    return lc.FxSnapshot(day, rates, today)


async def run_calculation(session: AsyncSession, data: CalcIn, today: date) -> dict[str, Any]:
    result = lc.calculate_landed_cost(
        await to_input(session, data), await reference_for(session, data), await fx_snapshot(session, today)
    )
    return result


async def count_use(session: AsyncSession, secret: bytes, visitor: str, today: date) -> None:
    """Counts one run and, once per visitor per day, one visitor. The visitor is a keyed hash that cannot be reversed."""
    vh = bytes.fromhex(keyed_hash(secret, "tool", TOOL, today.isoformat(), visitor))
    seen = await session.execute(
        pg_insert(ToolSeen).values(day=today, tool=TOOL, visitor_hash=vh).on_conflict_do_nothing()
    )
    new_visitor = 1 if seen.rowcount else 0  # type: ignore[attr-defined]
    stmt = pg_insert(ToolUsageDaily).values(day=today, tool=TOOL, runs=1, visitors=new_visitor)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[ToolUsageDaily.day, ToolUsageDaily.tool],
            set_={"runs": ToolUsageDaily.runs + 1, "visitors": ToolUsageDaily.visitors + new_visitor},
        )
    )


async def options(session: AsyncSession) -> dict[str, Any]:
    return {
        "incoterms": (await ref.incoterms_out(session))["items"],
        "units": await ref.units_out(session),
        "containers": await ref.containers_out(session),
        "currencies": list(CURRENCIES),
        "countries": (await ref.countries_out(session))["items"],
        "limits": {"insurance_pct_max": 5, "duty_pct_max": 200, "tax_pct_max": 100, "default_insurance_pct": "0.3"},
    }


# ------------------------------------------------------------------ prefills
def new_token() -> str:
    return secrets.token_urlsafe(16)[:22]


async def make_prefill(session: AsyncSession, data: PrefillIn) -> dict[str, Any]:
    token = new_token()
    payload = data.model_dump(mode="json", exclude_none=True)
    expires = datetime.now(UTC) + timedelta(minutes=PREFILL_MINUTES)
    session.add(CalcPrefill(token_hash=bytes.fromhex(sha256_hex(token)), payload=payload, expires_at=expires))
    return {"token": token, "expires_at": expires.isoformat()}


def prefill_expired() -> AppError:
    return AppError(
        "PREFILL_EXPIRED", "This link was already used or has expired. Start again from the calculator.", 410
    )


async def _prefill(session: AsyncSession, token: str, *, lock: bool) -> CalcPrefill:
    stmt = select(CalcPrefill).where(CalcPrefill.token_hash == bytes.fromhex(sha256_hex(token)))
    row = (await session.execute(stmt.with_for_update() if lock else stmt)).scalar_one_or_none()
    if row is None:
        raise AppError("NOT_FOUND", "We could not find that link.", 404)
    if row.used_at is not None or row.expires_at <= datetime.now(UTC):
        raise prefill_expired()
    return row


async def read_prefill(session: AsyncSession, token: str) -> dict[str, Any]:
    return {"kind": "rfq", "fields": (await _prefill(session, token, lock=False)).payload}


async def consume_prefill(session: AsyncSession, token: str) -> dict[str, Any]:
    """For Module 2: marks the token used inside the caller's transaction and returns its fields."""
    row = await _prefill(session, token, lock=True)
    row.used_at = datetime.now(UTC)
    return dict(row.payload)


# ------------------------------------------------------------------ saved estimates
def estimate_out(row: LandedCostEstimate, *, detail: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row.id, "name": row.name, "created_at": row.created_at.isoformat(), "total": row.result.get("total"),
        "currency": row.result.get("currency"), "fx_day": row.fx_day.isoformat() if row.fx_day else None,
        "tariff_checked_on": row.tariff_checked_on.isoformat() if row.tariff_checked_on else None,
    }  # fmt: skip
    if detail:
        out.update(inputs=row.inputs, result=row.result)
    return out


async def save_estimate(
    session: AsyncSession, user_id: str, company_id: str, name: str, data: CalcIn, today: date
) -> dict[str, Any]:
    count = (
        await session.execute(
            select(func.count()).select_from(LandedCostEstimate).where(LandedCostEstimate.company_id == company_id)
        )
    ).scalar_one()
    if count >= ESTIMATE_LIMIT:
        raise AppError("ESTIMATE_LIMIT", "You can keep up to 50 estimates. Delete one to save a new one.", 409)
    result = await run_calculation(
        session, data, today
    )  # always computed here; nothing the caller sends as a result is kept
    row = LandedCostEstimate(
        user_id=user_id, company_id=company_id, name=name, inputs=data.model_dump(mode="json", exclude_none=True), result=result,
        fx_day=date.fromisoformat(result["fx"]["day"]) if result["fx"].get("day") else None,
        tariff_checked_on=date.fromisoformat(result["rates"]["checked_on"]) if result["rates"].get("checked_on") else None,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return estimate_out(row, detail=True)


async def list_estimates(session: AsyncSession, company_id: str, limit: int) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(LandedCostEstimate)
            .where(LandedCostEstimate.company_id == company_id)
            .order_by(LandedCostEstimate.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    return {"items": [estimate_out(r, detail=False) for r in rows]}


def estimate_missing() -> AppError:
    return AppError("NOT_FOUND", "We could not find that estimate.", 404)


async def get_estimate(session: AsyncSession, company_id: str, estimate_id: str) -> LandedCostEstimate:
    row = (
        await session.execute(
            select(LandedCostEstimate).where(
                LandedCostEstimate.id == estimate_id, LandedCostEstimate.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise estimate_missing()
    return row


async def delete_estimate(
    session: AsyncSession, company_id: str, estimate_id: str, user_id: str, is_admin: bool
) -> None:
    row = await get_estimate(session, company_id, estimate_id)
    if row.user_id != user_id and not is_admin:
        raise AppError("FORBIDDEN", "Only the person who saved it, or an admin, can delete this.", 403)
    await session.execute(delete(LandedCostEstimate).where(LandedCostEstimate.id == row.id))

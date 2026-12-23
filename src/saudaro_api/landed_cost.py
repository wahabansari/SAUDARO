"""The landed cost calculation (docs/backend-module6.md section 4.1): one pure function, no database, no randomness.

Money rules: `Decimal` only (a test fails the build if the word for a binary float call appears in this file). Every
line is rounded half up to a whole unit of the currency and the next step uses the rounded value, so the printed
lines always add up to the total. The doc says "the minor unit" in one place and prints whole numbers in its worked
example (281, 4,704, 4,939, total 104,924); the worked example is the golden test, so whole units win. The per unit
price is the only amount shown with the currency decimals.
"""

import math
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from saudaro_api.errors import AppError
from saudaro_api.money import decimals

WHOLE = Decimal(1)
HUNDRED = Decimal(100)
DEFAULT_INSURANCE_PCT = Decimal("0.3")
FX_STALE_DAYS = 3
RATES_STALE_DAYS = 180
SELLER_FREIGHT_TERMS = {"CFR", "CPT", "CIF", "CIP", "DAP", "DPU", "DDP"}


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class CalcInput:
    quantity: Decimal
    unit_price: Money
    incoterm: str
    show_in: str
    freight: Money | None = None
    freight_mode: str = "total"
    containers: int | None = None
    insurance_pct: Decimal | None = None
    local_charges: Money | None = None
    duty_pct: Decimal | None = None
    tax_pct: Decimal | None = None
    included_transport: Decimal | None = None
    unit_to_tonne: Decimal | None = None
    container_payload_t: Decimal | None = None


@dataclass(frozen=True)
class DutyInfo:
    pct: Decimal
    checked_on: date
    note: str | None = None


@dataclass(frozen=True)
class CountryInfo:
    code: str
    basis: str
    tax_label: str
    tax_rate: Decimal
    checked_on: date


@dataclass(frozen=True)
class Reference:
    """What the calculation reads besides the inputs. A rule is `incoterms.calc_rule`."""

    rule: dict[str, Any]
    country_code: str | None
    country: CountryInfo | None
    duty: DutyInfo | None


@dataclass(frozen=True)
class FxSnapshot:
    day: date | None
    per_usd: dict[str, Decimal]
    today: date

    def convert(self, amount: Decimal, source: str, target: str) -> Decimal:
        if source == target:
            return amount
        try:
            return amount / self.per_usd[source] * self.per_usd[target]
        except KeyError:
            raise AppError("FX_UNAVAILABLE", "Exchange rates are not available right now.", 503) from None


@dataclass
class _Run:
    warnings: list[str] = field(default_factory=list)

    def warn(self, code: str) -> None:
        if code not in self.warnings:
            self.warnings.append(code)


def whole(amount: Decimal) -> Decimal:
    return amount.quantize(WHOLE, rounding=ROUND_HALF_UP)


def pct_text(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text if "." in text or text != "-0" else "0"


def containers_for(quantity: Decimal, to_tonne: Decimal | None, payload_t: Decimal | None) -> int | None:
    """A helper for the freight field: whole containers needed, or None when the unit has no weight."""
    if to_tonne is None or not payload_t:
        return None
    return math.ceil(quantity * to_tonne / payload_t)


def _field_error(code: str, field_name: str, message: str) -> AppError:
    return AppError(code, message, 422, extra={"field_errors": [{"field": field_name, "message": message}]})


def _rates(data: CalcInput, ref: Reference, run: _Run) -> tuple[Decimal, Decimal, str, str, date | None, str]:
    """Duty %, tax %, tax label, valuation basis, the date the rates were checked, and where they came from."""
    country = ref.country
    basis = country.basis if country else "CIF"
    label = country.tax_label if country else "Tax"
    if data.duty_pct is not None:
        duty = data.duty_pct
        run.warn("DUTY_OVERRIDDEN")
    elif ref.duty is not None:
        duty = ref.duty.pct
    else:
        raise _field_error("RATES_REQUIRED", "duty_pct", "We have no duty rate for this code and country. Enter one.")
    if data.tax_pct is not None:
        tax = data.tax_pct
        run.warn("TAX_OVERRIDDEN")
    elif country is not None:
        tax = country.tax_rate
    else:
        raise _field_error("RATES_REQUIRED", "tax_pct", "We have no tax rate for this country. Enter one.")
    dates = [d for d in (ref.duty.checked_on if ref.duty else None, country.checked_on if country else None) if d]
    checked = min(dates) if dates else None
    typed = data.duty_pct is not None and data.tax_pct is not None
    return duty, tax, label, basis, checked, "typed" if typed else "tariff"


def calculate_landed_cost(data: CalcInput, ref: Reference, fx: FxSnapshot) -> dict[str, Any]:
    run = _Run()
    rule = ref.rule
    price_cur = data.unit_price.currency

    def to_price(m: Money) -> Decimal:
        return whole(fx.convert(m.amount, m.currency, price_cur))

    containers = data.containers
    if containers is None:
        containers = containers_for(data.quantity, data.unit_to_tonne, data.container_payload_t)

    goods = whole(data.quantity * data.unit_price.amount)

    # Freight: only when the buyer pays it. A typed value for a line the seller already pays is ignored.
    freight = Decimal(0)
    if data.freight is not None and data.freight.amount > 0:
        if rule["freight_by"] == "buyer":
            raw = data.freight.amount
            if data.freight_mode == "per_container":
                if not containers:
                    raise _field_error("VALIDATION_FAILED", "containers", "Enter the number of containers.")
                raw = raw * containers
            freight = to_price(Money(raw, data.freight.currency))
        else:
            run.warn("LINE_INCLUDED_IN_PRICE")

    insurance = Decimal(0)
    if rule["insurance_by"] == "buyer":
        rate = data.insurance_pct if data.insurance_pct is not None else DEFAULT_INSURANCE_PCT
        insurance = whole((goods + freight) * rate / HUNDRED)
    elif data.insurance_pct is not None and data.insurance_pct > 0:
        run.warn("LINE_INCLUDED_IN_PRICE")
    rate_used = (data.insurance_pct if data.insurance_pct is not None else DEFAULT_INSURANCE_PCT) if insurance else None

    duty_pct, tax_pct, tax_label, basis, checked_on, source = _rates(data, ref, run)

    if basis == "FOB":
        included = data.included_transport or Decimal(0)
        if data.included_transport is None and data.incoterm in SELLER_FREIGHT_TERMS:
            run.warn("FOB_BASIS_ESTIMATE")
        customs_value = max(goods - whole(included), Decimal(0))
    else:
        customs_value = goods + freight + insurance

    taxes_by_buyer = rule["import_taxes_by"] == "buyer"
    duty = whole(customs_value * duty_pct / HUNDRED) if taxes_by_buyer else Decimal(0)
    tax = whole((customs_value + duty) * tax_pct / HUNDRED) if taxes_by_buyer else Decimal(0)

    local = Decimal(0)
    if data.local_charges is not None and data.local_charges.amount > 0:
        if rule.get("local_charges", True):
            local = to_price(data.local_charges)
        else:
            run.warn("LINE_INCLUDED_IN_PRICE")

    lines_price = {"goods": goods, "freight": freight, "insurance": insurance, "duty": duty, "tax": tax, "local": local}

    show = data.show_in
    converted = show != price_cur
    lines = {k: (whole(fx.convert(v, price_cur, show)) if converted else v) for k, v in lines_price.items()}
    customs_shown = whole(fx.convert(customs_value, price_cur, show)) if converted else customs_value
    total = sum(lines.values(), Decimal(0))
    places = decimals(show)
    quant = Decimal(1).scaleb(-places)
    per_unit = (total / data.quantity).quantize(quant, rounding=ROUND_HALF_UP)
    markup = (
        ((total - lines["goods"]) / lines["goods"] * HUNDRED).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if lines["goods"]
        else Decimal(0)
    )

    def text(value: Decimal) -> str:
        return format(value.quantize(quant), "f")

    out_lines: list[dict[str, Any]] = []
    for key in ("goods", "freight", "insurance", "duty", "tax", "local"):
        item: dict[str, Any] = {"key": key, "amount": text(lines[key])}
        if key == "insurance" and rate_used is not None:
            item["rate_pct"] = pct_text(rate_used)
        if key == "duty" and taxes_by_buyer:
            item["rate_pct"] = pct_text(duty_pct)
        if key == "tax" and taxes_by_buyer:
            item["rate_pct"] = pct_text(tax_pct)
            item["label"] = tax_label
        out_lines.append(item)

    if checked_on and (fx.today - checked_on).days > RATES_STALE_DAYS and source == "tariff":
        run.warn("RATES_STALE")
    if fx.day is None or (fx.today - fx.day).days > FX_STALE_DAYS:
        run.warn("FX_STALE")

    fx_part: dict[str, Any] = {"day": fx.day.isoformat() if fx.day else None, "converted": converted}
    mixed = any(m is not None and m.currency != price_cur for m in (data.freight, data.local_charges))
    if converted or mixed:
        used = {price_cur, show} | {m.currency for m in (data.freight, data.local_charges) if m is not None}
        fx_part["rates"] = {c: format(fx.per_usd[c].normalize(), "f") for c in sorted(used) if c in fx.per_usd}

    return {
        "currency": show,
        "lines": out_lines,
        "customs_value": {"amount": text(customs_shown), "basis": basis},
        "total": text(total),
        "per_unit": format(per_unit, "f"),
        "markup_pct": format(markup, "f"),
        "containers": containers,
        "rates": {"country": ref.country_code, "source": source, "checked_on": checked_on.isoformat() if checked_on else None,
                  "stale": "RATES_STALE" in run.warnings},
        "fx": fx_part,
        "warnings": run.warnings,
    }  # fmt: skip

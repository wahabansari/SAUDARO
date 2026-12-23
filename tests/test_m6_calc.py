"""Module 6: the landed cost function with fixed data (docs/backend-module6.md 4.1 and the test table in 11)."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path
from typing import Any

import pytest

from saudaro_api import landed_cost as lc
from saudaro_api.errors import AppError

TODAY = date(2026, 12, 23)
RULES = {
    "FOB": {"freight_by": "buyer", "insurance_by": "buyer", "import_taxes_by": "buyer", "local_charges": True},
    "CFR": {"freight_by": "seller", "insurance_by": "buyer", "import_taxes_by": "buyer", "local_charges": True},
    "CIF": {"freight_by": "seller", "insurance_by": "seller", "import_taxes_by": "buyer", "local_charges": True},
    "DDP": {"freight_by": "seller", "insurance_by": "seller", "import_taxes_by": "seller", "local_charges": False},
}
UAE = lc.CountryInfo("AE", "CIF", "VAT", D("5"), date(2026, 12, 1))
USA = lc.CountryInfo("US", "FOB", "Sales tax", D("0"), date(2026, 12, 1))
DUTY5 = lc.DutyInfo(D("5"), date(2026, 12, 1))
FX = lc.FxSnapshot(
    date(2026, 12, 23), {"USD": D(1), "EUR": D("0.92"), "AED": D("3.6725"), "JPY": D("150"), "PKR": D("280")}, TODAY
)


def run(
    term: str = "FOB",
    country: lc.CountryInfo | None = UAE,
    duty: lc.DutyInfo | None = DUTY5,
    show: str = "USD",
    **kw: Any,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "quantity": D(100), "unit_price": lc.Money(D(900), "USD"), "incoterm": term, "show_in": show,
        "freight": lc.Money(D(3800), "USD"), "insurance_pct": D("0.3"), "local_charges": lc.Money(D(1200), "USD"),
        "containers": 4,
    }  # fmt: skip
    base.update(kw)
    ref = lc.Reference(RULES.get(term, RULES["FOB"]), country.code if country else None, country, duty)
    return lc.calculate_landed_cost(lc.CalcInput(**base), ref, FX)


def line(out: dict[str, Any], key: str) -> str:
    return str(next(x for x in out["lines"] if x["key"] == key)["amount"])


def test_worked_example_is_exactly_104924() -> None:
    out = run()
    assert [line(out, k) for k in ("goods", "freight", "insurance", "duty", "tax", "local")] == [
        "90000.00", "3800.00", "281.00", "4704.00", "4939.00", "1200.00",
    ]  # fmt: skip
    assert out["customs_value"] == {"amount": "94081.00", "basis": "CIF"}
    assert out["total"] == "104924.00"
    assert out["per_unit"] == "1049.24"
    assert out["markup_pct"] == "16.6"
    assert out["warnings"] == []
    assert out["containers"] == 4


def test_cif_ignores_typed_freight_and_insurance() -> None:
    out = run("CIF")
    assert line(out, "freight") == "0.00" and line(out, "insurance") == "0.00"
    assert "LINE_INCLUDED_IN_PRICE" in out["warnings"]


def test_ddp_has_no_duty_tax_or_local() -> None:
    out = run("DDP")
    assert line(out, "duty") == "0.00" and line(out, "tax") == "0.00" and line(out, "local") == "0.00"
    assert out["total"] == "90000.00"


def test_cfr_adds_insurance_but_not_freight() -> None:
    out = run("CFR")
    assert line(out, "freight") == "0.00"
    assert line(out, "insurance") == "270.00"  # 0.3% of 90,000


def test_us_basis_fob_with_and_without_included_transport() -> None:
    ten = lc.DutyInfo(D("10"), date(2026, 12, 1))
    plain = run("FOB", USA, ten)
    assert plain["customs_value"]["amount"] == "90000.00" and plain["warnings"] == []
    seller = run("CIF", USA, ten, included_transport=None)
    assert "FOB_BASIS_ESTIMATE" in seller["warnings"]
    given = run("CIF", USA, ten, included_transport=D(4000))
    assert given["customs_value"]["amount"] == "86000.00" and "FOB_BASIS_ESTIMATE" not in given["warnings"]


def test_jpy_rounds_half_up_with_no_decimals() -> None:
    out = run(
        unit_price=lc.Money(D("10.5"), "JPY"), quantity=D(1), freight=None, local_charges=None, show_in="JPY",
        duty=lc.DutyInfo(D(0), date(2026, 12, 1)),
    )  # fmt: skip
    assert line(out, "goods") == "11"  # 10.5 rounds up
    assert "." not in out["total"]


def test_mixed_currencies_total_is_sum_of_rounded_lines() -> None:
    out = run(freight=lc.Money(D(3500), "EUR"), show_in="AED")
    total = sum(D(x["amount"]) for x in out["lines"])
    assert D(out["total"]) == total
    assert out["fx"]["converted"] is True and out["fx"]["rates"]["AED"] == "3.6725"


def test_typed_rates_warn_and_missing_rates_fail() -> None:
    out = run(duty_pct=D("7"), tax_pct=D("10"))
    assert {"DUTY_OVERRIDDEN", "TAX_OVERRIDDEN"} <= set(out["warnings"]) and out["rates"]["source"] == "typed"
    with pytest.raises(AppError) as err:
        run(country=None, duty=None)
    assert err.value.code == "RATES_REQUIRED"
    with pytest.raises(AppError) as err2:
        run(duty=None)
    assert err2.value.extra["field_errors"][0]["field"] == "duty_pct"


def test_container_helper() -> None:
    assert lc.containers_for(D(100), D(1), D(25)) == 4
    assert lc.containers_for(D(101), D(1), D(25)) == 5
    assert lc.containers_for(D(100), None, D(25)) is None


def test_stale_data_warns() -> None:
    old = lc.CountryInfo("AE", "CIF", "VAT", D("5"), date(2026, 1, 1))
    ref = lc.Reference(RULES["FOB"], "AE", old, lc.DutyInfo(D("5"), date(2026, 1, 1)))
    stale_fx = lc.FxSnapshot(date(2026, 12, 1), FX.per_usd, TODAY)
    data = lc.CalcInput(D(1), lc.Money(D(100), "USD"), "FOB", "USD")
    out = lc.calculate_landed_cost(data, ref, stale_fx)
    assert {"RATES_STALE", "FX_STALE"} <= set(out["warnings"])


def test_no_binary_float_in_the_calculator() -> None:
    source = Path(lc.__file__).read_text(encoding="utf-8")
    assert "float" + "(" not in source

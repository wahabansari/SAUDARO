"""Module 5: invoice arithmetic, Incoterm rules and words (no database)."""

from decimal import Decimal as D

import pytest

from saudaro_api import invoice_calc as calc


def line(qty: str, price: str) -> calc.Line:
    return calc.Line("Rice", D(qty), "MT", D(price))


def test_each_line_rounds_half_up_to_the_currency() -> None:
    t = calc.calculate([line("1.5", "10.005")], currency="USD", incoterm="FOB")
    assert t.amounts == [D("15.01")] and t.total == D("15.01")


def test_japanese_yen_has_no_decimals() -> None:
    t = calc.calculate([line("3", "10.5")], currency="JPY", incoterm="FOB")
    assert t.amounts == [D("32")] or t.amounts == [D("32")]  # 31.5 rounds half up
    assert t.words.startswith("JPY") and "/100" not in t.words


@pytest.mark.parametrize(
    ("term", "freight", "insurance"),
    [("EXW", True, True), ("FOB", True, True), ("CFR", False, True), ("CPT", False, True),
     ("CIF", False, False), ("DDP", False, False), ("DAP", False, False)],
)  # fmt: skip
def test_incoterm_decides_which_extra_costs_are_stored(term: str, freight: bool, insurance: bool) -> None:
    t = calc.calculate([line("1", "100")], currency="USD", incoterm=term, freight=D(10), insurance=D(5))
    assert (t.freight > 0, t.insurance > 0) == (freight, insurance)
    assert t.total == D(100) + t.freight + t.insurance


def test_discount_and_words() -> None:
    t = calc.calculate([line("2", "50")], currency="USD", incoterm="FOB", discount=D("0.50"))
    assert t.total == D("99.50")
    assert t.words == "USD Ninety-nine and 50/100 only"


def test_the_iban_is_masked_to_its_last_four() -> None:
    assert calc.mask_iban("GB82 WEST 1234 5698 7654 32").endswith("5432")
    assert "WEST" not in calc.mask_iban("GB82WEST12345698765432")

"""Invoice arithmetic. Pure functions: the server is the only place a total is worked out (section 4)."""

from dataclasses import dataclass
from decimal import Decimal

from num2words import num2words

from saudaro_api.money import CURRENCIES, decimals, quantize

# Which Incoterms put freight and insurance in the goods price (the invoice then stores 0 for them).
FREIGHT_NOT_INCLUDED = {"EXW", "FCA", "FAS", "FOB"}
FREIGHT_INCLUDED = {"CFR", "CPT"}
FREIGHT_AND_INSURANCE_INCLUDED = {"CIF", "CIP", "DAP", "DPU", "DDP"}
INCOTERMS = tuple(sorted(FREIGHT_NOT_INCLUDED | FREIGHT_INCLUDED | FREIGHT_AND_INSURANCE_INCLUDED))
UNITS = ("MT", "kg", "piece", "carton", "pcs", "box", "bag", "set", "litre", "m", "dozen")
PREFIX = {"proforma": "PI", "commercial": "CI", "credit_note": "CN"}
MAX_ITEMS = 50
ZERO = Decimal(0)


@dataclass(frozen=True)
class Line:
    description: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    hs_code: str | None = None


@dataclass(frozen=True)
class Totals:
    amounts: list[Decimal]
    subtotal: Decimal
    freight: Decimal
    insurance: Decimal
    discount: Decimal
    total: Decimal
    words: str
    freight_allowed: bool
    insurance_allowed: bool


def freight_rules(incoterm: str | None) -> tuple[bool, bool]:
    """(freight may be entered, insurance may be entered)."""
    if incoterm is None or incoterm in FREIGHT_NOT_INCLUDED:
        return True, True
    if incoterm in FREIGHT_INCLUDED:
        return False, True
    return False, False


def total_in_words(total: Decimal, currency: str) -> str:
    whole = int(total)
    words = num2words(whole, lang="en").replace(",", "")
    text = f"{currency} {words[:1].upper()}{words[1:]}"
    if decimals(currency):
        text += f" and {int((total - whole) * 100):02d}/100"
    return f"{text} only"


def calculate(
    lines: list[Line],
    *,
    currency: str,
    incoterm: str | None,
    freight: Decimal = ZERO,
    insurance: Decimal = ZERO,
    discount: Decimal = ZERO,
) -> Totals:
    if currency not in CURRENCIES:
        raise ValueError("currency")
    amounts = [quantize(ln.quantity * ln.unit_price, currency) for ln in lines]
    subtotal = sum(amounts, ZERO)
    can_freight, can_insurance = freight_rules(incoterm)
    freight = quantize(freight, currency) if can_freight else ZERO
    insurance = quantize(insurance, currency) if can_insurance else ZERO
    discount = quantize(discount, currency)
    total = subtotal + freight + insurance - discount
    return Totals(
        amounts, subtotal, freight, insurance, discount, total,
        total_in_words(total, currency) if total > 0 else "", can_freight, can_insurance,
    )  # fmt: skip


def mask_iban(value: str) -> str:
    """Only the last four characters leave the system in a PDF (conflict 1)."""
    clean = value.replace(" ", "")
    return clean if len(clean) <= 4 else f"{'•' * (len(clean) - 4)}{clean[-4:]}"

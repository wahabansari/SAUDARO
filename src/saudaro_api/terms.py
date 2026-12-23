"""The fixed payment-terms catalogue (doc 5.1). Free text from Module 3 is mapped onto it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Terms:
    code: str
    label: str
    method: str  # tt | lc | other
    steps: tuple[tuple[int, str, str], ...]  # percent, trigger, label


TERMS: dict[str, Terms] = {
    t.code: t
    for t in (
        Terms("TT_100_ADVANCE", "T/T 100% advance", "tt", ((100, "on_order", "Full advance"),)),
        Terms(
            "TT_50_50",
            "T/T 50% advance, 50% against documents",
            "tt",
            ((50, "on_order", "Advance 50%"), (50, "against_documents", "Balance 50% against documents")),
        ),
        Terms(
            "TT_30_70",
            "T/T 30% advance, 70% against documents",
            "tt",
            ((30, "on_order", "Advance 30%"), (70, "against_documents", "Balance 70% against documents")),
        ),
        Terms(
            "TT_30_40_30",
            "T/T 30% advance, 40% after inspection, 30% against documents",
            "tt",
            (
                (30, "on_order", "Advance 30%"),
                (40, "after_inspection", "After inspection 40%"),
                (30, "against_documents", "Against documents 30%"),
            ),
        ),
        Terms("TT_AFTER_DELIVERY", "T/T after delivery", "tt", ((100, "on_delivery", "Payment after delivery"),)),
        Terms("LC_AT_SIGHT", "L/C at sight", "lc", ((100, "lc", "Letter of credit at sight"),)),
        Terms("OTHER", "Other terms", "other", ((100, "on_order", "Payment as agreed"),)),
    )
}

_ALIASES = {
    "l/c at sight": "LC_AT_SIGHT",
    "lc at sight": "LC_AT_SIGHT",
    "t/t 30% advance, 70% against copy of documents": "TT_30_70",
    "t/t 30% advance, 70% against documents": "TT_30_70",
    "t/t 50% advance, 50% against documents": "TT_50_50",
    "t/t 100% advance": "TT_100_ADVANCE",
    "t/t after delivery": "TT_AFTER_DELIVERY",
}


def resolve(value: str | None) -> str:
    """A code, one of the labels the forms offer, or anything else (kept as OTHER)."""
    if not value:
        return "OTHER"
    cleaned = value.strip()
    if cleaned.upper() in TERMS:
        return cleaned.upper()
    key = " ".join(cleaned.lower().split())
    if key in _ALIASES:
        return _ALIASES[key]
    for t in TERMS.values():
        if t.label.lower() == key:
            return t.code
    return "OTHER"

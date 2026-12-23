"""Money in Module 4: Decimal only, rounded half up, never converted between currencies."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from saudaro_api.errors import AppError

ZERO_DECIMAL = {"JPY"}
CURRENCIES = ("USD", "EUR", "GBP", "AED", "PKR", "INR", "CNY", "JPY")


def decimals(currency: str) -> int:
    return 0 if currency in ZERO_DECIMAL else 2


def _exp(currency: str) -> Decimal:
    return Decimal(1).scaleb(-decimals(currency))


def quantize(amount: Decimal, currency: str) -> Decimal:
    return amount.quantize(_exp(currency), rounding=ROUND_HALF_UP)


def parse_amount(value: str | Decimal | int, currency: str, field: str = "amount") -> Decimal:
    """Reads an amount that must already have the right number of decimals. Too many is an error, not a rounding."""
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise _bad(field, "Enter a valid amount.") from None
    if not amount.is_finite() or amount <= 0:
        raise _bad(field, "The amount must be above 0.")
    if amount != quantize(amount, currency):
        places = decimals(currency)
        raise _bad(field, f"{currency} amounts have at most {places} decimal places.")
    if amount >= Decimal("1e12"):
        raise _bad(field, "That amount is too large.")
    return amount


def _bad(field: str, message: str) -> AppError:
    return AppError(
        "VALIDATION_FAILED",
        "Some fields are not valid.",
        422,
        extra={"field_errors": [{"field": field, "message": message}]},
    )


def text(amount: Decimal) -> str:
    return format(amount, "f")


def build_plan(total: Decimal, currency: str, steps: list[tuple[int, str, str]]) -> list[dict[str, object]]:
    """Every step but the last is rounded half up; the last takes the remainder, so the plan adds up exactly."""
    if sum(s[0] for s in steps) != 100:
        raise ValueError("percentages must add up to 100")
    plan: list[dict[str, object]] = []
    used = Decimal(0)
    for i, (percent, trigger, label) in enumerate(steps):
        last = i == len(steps) - 1
        amount = total - used if last else quantize(total * percent / 100, currency)
        used += amount
        plan.append(
            {
                "position": i + 1,
                "percent": percent,
                "trigger": trigger,
                "label": label,
                "amount": amount,
                "currency": currency,
            }
        )
    return plan

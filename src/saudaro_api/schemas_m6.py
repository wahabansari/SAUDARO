"""Module 6 request shapes (docs/backend-module6.md section 10). Every model refuses unknown fields, amounts are
strings, and text is cleaned (tags stripped, NFC, control characters removed) before the length check."""

import re
import unicodedata
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, model_validator

from saudaro_api.schemas import Currency, Strict
from saudaro_api.textutil import clean_text

Incoterm = Literal["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
TicketTopic = Literal["account", "rfq", "order", "payment", "verification", "invoice", "bug", "other"]
AMOUNT = re.compile(r"^\d{1,12}(\.\d{1,4})?$")
PERCENT = re.compile(r"^\d{1,3}(\.\d{1,3})?$")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HEADER_BREAK = re.compile(r"[\r\n]")


def tidy(value: Any, *, lines: bool = False) -> Any:
    if not isinstance(value, str):
        return value
    text = unicodedata.normalize("NFC", _CONTROL.sub("", value))
    if lines:
        return "\n".join(
            clean_text(part) for part in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        ).strip()
    return clean_text(text.replace("\n", " ").replace("\r", " "))


def short(min_length: int, max_length: int) -> Any:
    return Annotated[str, BeforeValidator(tidy), StringConstraints(min_length=min_length, max_length=max_length)]


def _refuse_break(value: Any) -> Any:
    if isinstance(value, str) and HEADER_BREAK.search(value):
        raise ValueError("Line breaks are not allowed here.")
    return tidy(value)


def one_line(min_length: int, max_length: int) -> Any:
    """For text that ends up in an e-mail header or subject: a CR or LF is refused, not quietly turned into a space."""
    return Annotated[
        str, BeforeValidator(_refuse_break), StringConstraints(min_length=min_length, max_length=max_length)
    ]


def long_text(min_length: int, max_length: int) -> Any:
    return Annotated[
        str,
        BeforeValidator(lambda v: tidy(v, lines=True)),
        StringConstraints(min_length=min_length, max_length=max_length),
    ]


def _amount(value: str) -> str:
    if not AMOUNT.match(value):
        raise ValueError("Enter a plain number, up to 4 decimals.")
    return value


def _percent(value: str) -> str:
    if not PERCENT.match(value):
        raise ValueError("Enter a plain percentage, up to 3 decimals.")
    return value


Amount = Annotated[str, AfterValidator(_amount)]
Percent = Annotated[str, AfterValidator(_percent)]


def normalise_hs(value: str) -> str:
    digits = re.sub(r"[\s.]", "", value)
    if not re.fullmatch(r"\d{6}", digits):
        raise ValueError("Enter a 6 digit HS code.")
    return digits


class MoneyIn(Strict):
    amount: Amount
    currency: Currency


class FreightIn(MoneyIn):
    mode: Literal["total", "per_container"] = "total"


class CalcIn(Strict):
    product_name: short(0, 120) | None = None  # type: ignore[valid-type]
    hs_code: Annotated[str, AfterValidator(normalise_hs)] | None = None
    quantity: Amount
    unit: short(1, 20)  # type: ignore[valid-type]
    unit_price: MoneyIn
    incoterm: Incoterm
    origin_port: short(5, 5) | None = None  # type: ignore[valid-type]
    destination_port: short(5, 5) | None = None  # type: ignore[valid-type]
    destination_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    container_type: short(1, 20) | None = None  # type: ignore[valid-type]
    containers: Annotated[int, Field(ge=1, le=10_000)] | None = None
    freight: FreightIn | None = None
    insurance_pct: Percent | None = None
    local_charges: MoneyIn | None = None
    duty_pct: Percent | None = None
    tax_pct: Percent | None = None
    included_transport: Amount | None = None
    show_in: Currency

    @model_validator(mode="after")
    def _checks(self) -> Self:
        if Decimal(self.quantity) <= 0 or Decimal(self.quantity) > Decimal(1_000_000_000):
            raise ValueError("quantity: Enter a quantity above 0 and up to 1,000,000,000.")
        if Decimal(self.unit_price.amount) <= 0:
            raise ValueError("unit_price: The price must be above 0.")
        if self.destination_port is None and self.destination_country is None:
            raise ValueError("destination_port: Choose where the goods are going.")
        if self.hs_code is None and self.duty_pct is None:
            raise ValueError("hs_code: Choose an HS code or type the duty rate.")
        for name, high in (("insurance_pct", 5), ("duty_pct", 200), ("tax_pct", 100)):
            value = getattr(self, name)
            if value is not None and Decimal(value) > high:
                raise ValueError(f"{name}: Enter a value from 0 to {high}.")
        if (
            self.freight
            and self.freight.mode == "per_container"
            and self.containers is None
            and not self.container_type
        ):
            raise ValueError("containers: Enter the number of containers.")
        return self


class PrefillIn(Strict):
    kind: Literal["rfq"] = "rfq"
    product_name: short(0, 120) | None = None  # type: ignore[valid-type]
    hs_code: Annotated[str, AfterValidator(normalise_hs)] | None = None
    quantity: Amount | None = None
    unit: short(1, 20) | None = None  # type: ignore[valid-type]
    incoterm: Incoterm | None = None
    destination_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    destination_port: short(5, 5) | None = None  # type: ignore[valid-type]
    unit_price: MoneyIn | None = None


class EstimateIn(Strict):
    name: short(1, 80)  # type: ignore[valid-type]
    inputs: CalcIn


class PrefsIn(Strict):
    display_currency: Currency | None = None


class ConsentIn(Strict):
    version: Annotated[int, Field(ge=1, le=1000)]
    choice: Literal["essential", "all"]


class TicketIn(Strict):
    name: one_line(2, 80)  # type: ignore[valid-type]
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254)]
    topic: TicketTopic
    linked_ref: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9 /_-]{1,40}$")] | None = None
    error_ref: (
        Annotated[
            str,
            StringConstraints(
                pattern=r"^(req_[A-Za-z0-9]{4,32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
            ),
        ]
        | None
    ) = None
    message: long_text(10, 4000)  # type: ignore[valid-type]
    attachment_ids: list[str] = Field(default_factory=list, max_length=20)  # the 5 file rule is ATTACHMENT_LIMIT
    website: str | None = Field(default=None, max_length=200)  # the hidden bot field: must stay empty
    form_started_at: int | None = Field(default=None, ge=0)  # milliseconds since 1970

    @model_validator(mode="after")
    def _email(self) -> Self:
        from email_validator import EmailNotValidError, validate_email

        try:
            self.email = validate_email(self.email, check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise ValueError("email: Enter a valid email address, like name@company.com.") from exc
        if HEADER_BREAK.search(self.email):
            raise ValueError("email: Enter a valid email address.")
        return self


class FeedbackIn(Strict):
    page_key: Annotated[str, StringConstraints(pattern=r"^(guide|help):[a-z0-9-]{3,80}$")]
    vote: Literal["yes", "no"]
    comment: short(1, 500) | None = None  # type: ignore[valid-type]

    @model_validator(mode="after")
    def _comment_only_with_no(self) -> Self:
        if self.comment is not None and self.vote != "no":
            raise ValueError("comment: A comment is only allowed with a No vote.")
        return self

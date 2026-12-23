"""Seller bank details: validation, masking and encryption. Stored as one encrypted JSON value."""

import json
from typing import Annotated, Any

from pydantic import StringConstraints, field_validator

from saudaro_api.money import CURRENCIES
from saudaro_api.names import normalise
from saudaro_api.schemas import Strict
from saudaro_api.security import FieldCrypto

# Countries that use IBAN. Elsewhere the number is a plain account number.
IBAN_COUNTRIES = {
    "AE", "AT", "BE", "BG", "CH", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU", "IE", "IL",
    "IS", "IT", "JO", "KW", "LB", "LI", "LT", "LU", "LV", "MT", "NL", "NO", "PK", "PL", "PT", "QA", "RO", "SA", "SE",
    "SI", "SK", "TR", "BH",
}  # fmt: skip
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=140)]
FIELDS = ("holder", "bank", "account", "swift", "currency", "country")


def iban_ok(value: str) -> bool:
    """Mod 97 check (ISO 13616)."""
    if len(value) < 15 or not value[:2].isalpha() or not value[2:4].isdigit():
        return False
    moved = value[4:] + value[:4]
    digits = "".join(str(int(ch, 36)) for ch in moved)
    return int(digits) % 97 == 1


class BankDetails(Strict):
    holder: Short
    bank: Short
    account: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=40)]
    swift: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=11)]
    currency: str
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]

    @field_validator("account")
    @classmethod
    def _account(cls, value: str) -> str:
        compact = value.replace(" ", "").replace("-", "").upper()
        if not compact.isalnum() or not 5 <= len(compact) <= 34:
            raise ValueError("Enter the IBAN or account number using letters and digits only.")
        if compact[:2] in IBAN_COUNTRIES and compact[:2].isalpha() and compact[2:4].isdigit() and not iban_ok(compact):
            raise ValueError("This IBAN is not valid. Check it digit by digit.")
        return compact

    @field_validator("swift")
    @classmethod
    def _swift(cls, value: str) -> str:
        code = value.replace(" ", "").upper()
        if len(code) not in (8, 11) or not code.isalnum():
            raise ValueError("A SWIFT or BIC code has 8 or 11 letters and digits.")
        return code

    @field_validator("currency")
    @classmethod
    def _currency(cls, value: str) -> str:
        if value not in CURRENCIES:
            raise ValueError("Choose a supported currency.")
        return value


def mask_account(account: str) -> str:
    """First two and last four characters."""
    return account if len(account) <= 6 else f"{account[:2]}{'•' * (len(account) - 6)}{account[-4:]}"


def holder_matches(holder: str, company_name: str) -> bool:
    return normalise(holder) == normalise(company_name)


def seal(crypto: FieldCrypto, details: BankDetails, *, context: str) -> bytes:
    return crypto.encrypt(json.dumps(details.model_dump(), separators=(",", ":")), context=context)


def unseal(crypto: FieldCrypto, blob: bytes, *, context: str) -> dict[str, Any]:
    return dict(json.loads(crypto.decrypt(blob, context=context)))


def masked_view(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out["account"] = mask_account(str(data["account"]))
    return out

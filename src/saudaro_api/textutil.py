"""Plain-text rules for anything a seller or buyer types: HTML is stripped on write, slugs are made here."""

import html
import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

import nh3
import pycountry
from pydantic import AfterValidator, BeforeValidator, StringConstraints
from slugify import slugify

_TAG = re.compile(r"<[^>]*>")
_SPACES = re.compile(r"[ \t]+")


def clean_text(value: str) -> str:
    """Strip every tag (nh3), turn entities back into characters, and drop anything tag-shaped that remains.

    The result is plain text. The website shows it through normal escaping, never as HTML.
    """
    stripped = html.unescape(nh3.clean(value, tags=set()))
    stripped = _TAG.sub("", stripped)
    return _SPACES.sub(" ", stripped).strip()


def _before(value: Any) -> Any:
    return clean_text(value) if isinstance(value, str) else value


def text_field(min_length: int, max_length: int) -> Any:
    """A string that is cleaned first and then length checked, so tags cannot be used to pass or dodge a limit."""
    return Annotated[str, BeforeValidator(_before), StringConstraints(min_length=min_length, max_length=max_length)]


def _check_country(value: str) -> str:
    if pycountry.countries.get(alpha_2=value) is None:
        raise ValueError("Choose a valid country.")
    return value


CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$"), AfterValidator(_check_country)]


def make_slug(value: str, max_length: int = 60) -> str:
    return slugify(value, max_length=max_length) or "item"


async def unique_slug(
    base: str, exists: Callable[[str], Awaitable[bool]], *, max_length: int = 60, limit: int = 200
) -> str:
    """`base`, or `base-2`, `base-3` ... the first one that is free. `exists` asks the database."""
    root = make_slug(base, max_length - 4)
    candidate = root
    for n in range(2, limit):
        if not await exists(candidate):
            return candidate
        candidate = f"{root}-{n}"
    raise ValueError("no free slug")

"""Company-name matching for document checks. No OCR: the uploader types the names, we compare them."""

import re
import unicodedata

from rapidfuzz import fuzz
from text_unidecode import unidecode  # type: ignore[import-untyped]

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalise(name: str) -> str:
    """Lower case, accents removed, punctuation removed, spaces collapsed. Company suffixes are kept."""
    plain = unidecode(unicodedata.normalize("NFKC", name)).lower()
    return " ".join(_PUNCT.sub(" ", plain).split())


def same_name(a: str, b: str) -> bool:
    return normalise(a) == normalise(b)


def similarity(a: str, b: str) -> int:
    return round(fuzz.ratio(normalise(a), normalise(b)))

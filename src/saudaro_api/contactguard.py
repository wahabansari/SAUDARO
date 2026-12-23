"""Finds phone numbers, emails, links and chat-app handles in free text and hides them until a deal exists.

Detection is a helper, not a promise (doc section 5): the patterns are reviewed monthly. The original text is kept
by the caller for staff for 30 days.
"""

import re
from dataclasses import dataclass

import phonenumbers

from saudaro_api.logging import get_logger

log = get_logger(__name__)

HIDDEN = "[contact hidden until the deal is agreed]"
LINK_HIDDEN = "[link hidden]"

_EMAIL = re.compile(r"[\w.+-]+\s?(?:@|\(at\)|\[at\])\s?[\w-]+(?:\s?(?:\.|\(dot\)|\[dot\])\s?[\w-]+)+", re.IGNORECASE)
_LINK = re.compile(
    r"(?:https?://|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|co|pk|in|ae|cn|info|biz|me|app|shop|store)\b\S*",
    re.IGNORECASE,
)
_APP = re.compile(
    r"\b(?:whats\s?app|wechat|we\s?chat|telegram|viber|signal|skype|imo|line)\b[^\d\n]{0,20}\+?\d[\d\s().-]{4,}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Guarded:
    text: str
    masked: bool


def _spans_phone(text: str, region: str | None) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for region_hint in (region, "US") if region and region != "US" else (region or "US",):
        try:
            for match in phonenumbers.PhoneNumberMatcher(text, region_hint, leniency=phonenumbers.Leniency.VALID):
                spans.append((match.start, match.end))
        except Exception as exc:  # a hostile string must never break sending
            log.warning("phone_scan_failed", error=type(exc).__name__)
    return spans


def _spans(pattern: re.Pattern[str], text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in pattern.finditer(text)]


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def guard(text: str, *, region: str | None, deal_agreed: bool) -> Guarded:
    """Before a deal: hide phones, emails, links and app handles. After a deal: phones and emails pass, links stay hidden."""
    emails = _spans(_EMAIL, text)
    contact = emails + _spans(_APP, text) + _spans_phone(text, region)
    links = _spans(_LINK, text)
    if deal_agreed:
        links = [(a, b) for a, b in links if not any(a < y and x < b for x, y in emails)]  # an email passes whole
        contact = []
    # Email addresses contain what looks like a domain, so they are taken first and links inside them are dropped.
    tagged = [(a, b, HIDDEN) for a, b in _merge(contact)]
    kept_links = [(a, b, LINK_HIDDEN if deal_agreed else HIDDEN) for a, b in links]
    kept_links = [(a, b, label) for a, b, label in kept_links if not any(a < y and x < b for x, y, _ in tagged)]
    all_spans = sorted([*tagged, *kept_links])
    if not all_spans:
        return Guarded(text, False)
    out: list[str] = []
    cursor = 0
    for start, end, label in all_spans:
        if start < cursor:
            continue
        out.append(text[cursor:start])
        out.append(label)
        cursor = end
    out.append(text[cursor:])
    return Guarded("".join(out), True)

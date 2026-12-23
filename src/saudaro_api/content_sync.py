"""`content sync` (docs/backend-module6.md sections 4.3, 5.6 and 10): reads the reviewed files in `content/` and `data/`,
validates every rule, and writes the reference tables. One transaction per file type, so a file that breaks a rule
changes nothing. Running it twice changes nothing the second time. Rows missing from the files are only listed unless
`prune` is set. Help articles are Markdown, turned into a small set of safe blocks: the API never returns HTML."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.db.session import Database
from saudaro_api.logging import get_logger
from saudaro_api.models_m6 import (
    ContainerType,
    ContentSyncRun,
    FaqItem,
    GlossaryTerm,
    HelpArticle,
    HelpTopic,
    HsAlias,
    HsCode,
    HsGroup,
    HsNote,
    HsParent,
    Incoterm,
    Port,
    SiteSetting,
    TariffCountry,
    TariffRate,
    Unit,
)

log = get_logger(__name__)
SLUG = re.compile(r"^[a-z0-9-]{3,80}$")
HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
TERMS = ("EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP")
TARIFF_FILE_KINDS = ("tariff_countries", "tariff_rates")
MAX_BODY_CHARS = 20_000
MAX_BLOCKS = 200


class ContentError(Exception):
    """A file broke a rule. The message names the file, the row and the rule."""

    def __init__(self, file: str, where: str, rule: str) -> None:
        super().__init__(f"{file} ({where}): {rule}")


@dataclass
class Report:
    kind: str
    added: int = 0
    changed: int = 0
    removed: int = 0
    missing: list[str] = field(default_factory=list)
    files_hash: str = ""


@dataclass(frozen=True)
class Spec:
    """How one file type maps to a table."""

    kind: str
    model: Any
    keys: tuple[str, ...]
    loader: Callable[["Loader"], list[dict[str, Any]]]
    files: tuple[str, ...]


# ------------------------------------------------------------------ reading files
class Loader:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, name: str) -> Path:
        return self.root / name

    def read(self, name: str) -> Any:
        path = self.path(name)
        if not path.exists():
            raise ContentError(name, "file", "the file is missing")
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ContentError(name, "yaml", f"not valid YAML: {exc}") from exc

    def rows(self, name: str, key: str | None = None) -> list[dict[str, Any]]:
        data = self.read(name)
        if key is not None:
            data = (data or {}).get(key)
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise ContentError(name, "top level", "expected a list of rows")
        return data

    def digest(self, names: tuple[str, ...]) -> str:
        h = hashlib.sha256()
        for name in names:
            path = self.path(name)
            if path.is_dir():
                for sub in sorted(path.glob("*")):
                    h.update(sub.name.encode() + sub.read_bytes())
            elif path.exists():
                h.update(name.encode() + path.read_bytes())
        return h.hexdigest()

    def links(self) -> "LinkRules":
        data = self.read("content/links.yml") or {}
        return LinkRules(set(data.get("paths") or []), tuple(data.get("prefixes") or []), set(data.get("hosts") or []))


@dataclass(frozen=True)
class LinkRules:
    paths: set[str]
    prefixes: tuple[str, ...]
    hosts: set[str]

    def check(self, file: str, where: str, href: str) -> bool:
        """Returns True for an external link. Raises for a link that is not on the list."""
        if href.startswith("/"):
            if href.split("#")[0].split("?")[0] in self.paths or href.startswith(self.prefixes):
                return False
            raise ContentError(file, where, f"the link {href} is not in content/links.yml")
        parsed = urlparse(href)
        if parsed.scheme == "https" and parsed.hostname in self.hosts:
            return True
        raise ContentError(file, where, f"the link {href} is not in content/links.yml")


def need(row: dict[str, Any], key: str, file: str, where: str, kind: type | tuple[type, ...] = str) -> Any:
    value = row.get(key)
    if value is None or not isinstance(value, kind) or (isinstance(value, str) and not value.strip()):
        raise ContentError(file, where, f"`{key}` is required")
    return value


def no_html(file: str, where: str, value: str) -> str:
    if HTML_TAG.search(value):
        raise ContentError(file, where, "raw HTML is not allowed")
    return value.strip()


def limit(file: str, where: str, name: str, value: str, high: int) -> str:
    if len(value) > high:
        raise ContentError(file, where, f"`{name}` is over {high} characters")
    return value


def as_date(file: str, where: str, value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ContentError(file, where, "dates must look like 2026-12-01") from None


# ------------------------------------------------------------------ simple reference files
def load_settings(ld: Loader) -> list[dict[str, Any]]:
    data = ld.read("content/settings.yml")
    if not isinstance(data, dict):
        raise ContentError("content/settings.yml", "top level", "expected key: value pairs")
    return [{"key": str(k), "value": v} for k, v in data.items()]


def load_units(ld: Loader) -> list[dict[str, Any]]:
    out = []
    for r in ld.rows("data/units.yml"):
        w = f"unit {r.get('code')}"
        kind = need(r, "kind", "data/units.yml", w)
        if kind not in ("weight", "count", "length", "area", "volume"):
            raise ContentError("data/units.yml", w, "unknown kind")
        to_tonne = Decimal(str(r["to_tonne"])).quantize(Decimal("1e-10")) if r.get("to_tonne") is not None else None
        out.append(
            {
                "code": need(r, "code", "data/units.yml", w),
                "label": need(r, "label", "data/units.yml", w),
                "kind": kind,
                "to_tonne": to_tonne,
            }
        )
    return out


def load_containers(ld: Loader) -> list[dict[str, Any]]:
    f = "data/containers.yml"
    return [
        {"code": need(r, "code", f, str(r)), "label": need(r, "label", f, str(r)),
         "payload_t": Decimal(str(need(r, "payload_t", f, str(r), (int, float)))),
         "inside_length_m": Decimal(str(need(r, "inside_length_m", f, str(r), (int, float))))}
        for r in ld.rows(f)
    ]  # fmt: skip


def load_ports(ld: Loader) -> list[dict[str, Any]]:
    f = "data/ports.yml"
    out = []
    for r in ld.rows(f):
        code = str(need(r, "unlocode", f, str(r)))
        if not re.fullmatch(r"[A-Z]{5}", code):
            raise ContentError(f, code, "a UN/LOCODE has 5 capital letters")
        out.append({"unlocode": code, "name": need(r, "name", f, code), "country_code": code[:2],
                    "is_sea": bool(r.get("sea", True)), "is_air": bool(r.get("air", False))})  # fmt: skip
    return out


def load_incoterms(ld: Loader) -> list[dict[str, Any]]:
    f = "content/incoterms.yml"
    out = []
    for i, r in enumerate(ld.rows(f, "terms")):
        code = need(r, "code", f, f"row {i + 1}")
        rule = need(r, "rule", f, code, dict)
        for key in ("freight_by", "insurance_by", "import_taxes_by"):
            if rule.get(key) not in ("buyer", "seller"):
                raise ContentError(f, code, f"rule.{key} must be buyer or seller")
        stages = need(r, "stages", f, code, dict)
        if len(stages) != 8 or set(stages.values()) - {"seller", "buyer"}:
            raise ContentError(f, code, "stages needs 8 letters, each seller or buyer")
        out.append({
            "code": code, "name": need(r, "name", f, code), "edition": str(need(r, "edition", f, code)),
            "group_letter": need(r, "group", f, code), "sea_only": bool(r.get("sea_only", False)),
            "summary": need(r, "summary", f, code), "good_for": need(r, "good_for", f, code),
            "risk_passes": need(r, "risk_passes", f, code), "stages": stages, "calc_rule": {**rule, "local_charges": rule.get("local_charges", True)},
            "sort": i + 1,
        })  # fmt: skip
    if {o["code"] for o in out} != set(TERMS):
        raise ContentError(f, "terms", "all 11 Incoterms must be present")
    return out


def load_hs_groups(ld: Loader) -> list[dict[str, Any]]:
    f = "data/hs_groups.yml"
    return [
        {"slug": need(r, "slug", f, str(r)), "label": need(r, "label", f, str(r)),
         "chapters": [str(c).zfill(2) for c in need(r, "chapters", f, str(r), list)], "sort": i + 1}
        for i, r in enumerate(ld.rows(f))
    ]  # fmt: skip


def load_hs_parents(ld: Loader) -> list[dict[str, Any]]:
    f = "data/hs_parents.yml"
    out = []
    for r in ld.rows(f):
        code = str(need(r, "code", f, str(r)))
        if not re.fullmatch(r"\d{2}(\d{2})?", code):
            raise ContentError(f, code, "a chapter has 2 digits and a heading 4")
        out.append(
            {"code": code, "level": "chapter" if len(code) == 2 else "heading", "title": need(r, "title", f, code)}
        )
    return out


def load_hs_codes(ld: Loader) -> list[dict[str, Any]]:
    f = "data/hs_codes.yml"
    out = []
    for r in ld.rows(f):
        code = str(need(r, "code", f, str(r)))
        if not re.fullmatch(r"\d{6}", code):
            raise ContentError(f, code, "an HS code has exactly 6 digits")
        plain_words = r.get("plain_words")
        if plain_words:
            limit(f, code, "plain_words", str(plain_words), 240)
        out.append({
            "code6": code, "chapter": code[:2], "heading": code[:4], "description": need(r, "description", f, code),
            "plain_words": plain_words, "examples": [str(x) for x in r.get("examples") or []],
            "keywords": [str(x).lower() for x in r.get("keywords") or []], "group_slug": r.get("group"),
            "edition": str(r.get("edition", "HS 2022")),
        })  # fmt: skip
    return out


def load_hs_aliases(ld: Loader) -> list[dict[str, Any]]:
    f = "data/hs_aliases.yml"
    return [
        {"term": str(need(r, "term", f, str(r))).lower(), "code6": str(need(r, "code", f, str(r))), "weight": int(r.get("weight", 1))}
        for r in ld.rows(f)
    ]  # fmt: skip


def load_hs_notes(ld: Loader) -> list[dict[str, Any]]:
    f = "data/hs_notes.yml"
    out = []
    for i, r in enumerate(ld.rows(f)):
        kind = need(r, "kind", f, f"row {i + 1}")
        if kind not in ("document", "check"):
            raise ContentError(f, f"row {i + 1}", "kind must be document or check")
        out.append({"scope_code": str(need(r, "scope", f, f"row {i + 1}")), "country_code": r.get("country"),
                    "kind": kind, "text": need(r, "text", f, f"row {i + 1}"), "sort": i})  # fmt: skip
    return out


def load_tariff_countries(ld: Loader) -> list[dict[str, Any]]:
    f = "data/tariff_countries.yml"
    out = []
    for r in ld.rows(f):
        code = need(r, "country", f, str(r))
        basis = need(r, "basis", f, code)
        if basis not in ("CIF", "FOB"):
            raise ContentError(f, code, "basis must be CIF or FOB")
        rate = Decimal(str(need(r, "tax_rate", f, code, (int, float))))
        if not 0 <= rate <= 100:
            raise ContentError(f, code, "tax_rate must be 0 to 100")
        out.append({
            "country_code": code, "name": need(r, "name", f, code), "currency": need(r, "currency", f, code),
            "valuation_basis": basis, "tax_label": need(r, "tax_label", f, code), "tax_rate": rate,
            "tax_base": r.get("tax_base", "customs_plus_duty"), "checked_on": as_date(f, code, need(r, "checked_on", f, code, (str, date))),
            "source_url": need(r, "source_url", f, code), "active": bool(r.get("active", True)),
        })  # fmt: skip
    return out


def load_tariff_rates(ld: Loader) -> list[dict[str, Any]]:
    f = "data/tariff_rates.yml"
    out = []
    for r in ld.rows(f):
        where = f"{r.get('country')} {r.get('code')}"
        duty = Decimal(str(need(r, "duty_pct", f, where, (int, float))))
        if not 0 <= duty <= 200:
            raise ContentError(f, where, "duty_pct must be 0 to 200")
        out.append({
            "country_code": need(r, "country", f, where), "code6": str(need(r, "code", f, where)), "duty_pct": duty,
            "rate_note": r.get("note"), "source_url": need(r, "source_url", f, where),
            "checked_on": as_date(f, where, need(r, "checked_on", f, where, (str, date))),
        })  # fmt: skip
    return out


def load_glossary(ld: Loader) -> list[dict[str, Any]]:
    f = "content/glossary.yml"
    out: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    for r in ld.rows(f, "terms"):
        slug = need(r, "slug", f, str(r))
        if not SLUG.match(slug):
            raise ContentError(f, slug, "slug needs 3 to 80 letters, digits or dashes")
        term = limit(f, slug, "term", no_html(f, slug, need(r, "term", f, slug)), 80)
        definition = limit(f, slug, "definition", no_html(f, slug, need(r, "definition", f, slug)), 400)
        aliases = [str(a) for a in r.get("aliases") or []]
        for name in [term, *aliases]:
            key = name.lower()
            if key in seen and seen[key] != slug:
                raise ContentError(f, slug, f"`{name}` is already used by {seen[key]}")
            seen[key] = slug
        out.append({"slug": slug, "term": term, "definition": definition, "letter": term[0].upper(), "aliases": aliases,
                    "related": [str(x) for x in r.get("related") or []], "status": r.get("status", "published")})  # fmt: skip
    return out


def load_faq(ld: Loader) -> list[dict[str, Any]]:
    f = "content/faq.yml"
    out = []
    for topic, items in (ld.read(f) or {}).items():
        if topic not in ("buyers", "sellers", "payments", "shipping"):
            raise ContentError(f, topic, "unknown topic")
        for i, r in enumerate(items):
            where = f"{topic} {i + 1}"
            q = limit(f, where, "question", no_html(f, where, need(r, "q", f, where)), 160)
            a = limit(f, where, "answer", no_html(f, where, need(r, "a", f, where)), 1200)
            out.append(
                {
                    "id": f"{topic}-{i + 1}",
                    "topic": topic,
                    "question": q,
                    "answer": a,
                    "sort": i,
                    "status": r.get("status", "published"),
                }
            )
    return out


def load_help_topics(ld: Loader) -> list[dict[str, Any]]:
    f = "content/help/topics.yml"
    return [
        {"slug": need(r, "slug", f, str(r)), "title": need(r, "title", f, str(r)), "blurb": need(r, "blurb", f, str(r)),
         "sort": i, "audience": r.get("audience", "both")}
        for i, r in enumerate(ld.rows(f, "topics"))
    ]  # fmt: skip


# ------------------------------------------------------------------ Markdown to safe blocks
def _md() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False}).enable("table")


def _inlines(file: str, where: str, token: Token, rules: LinkRules) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    strong = em = False
    href: str | None = None
    external = False
    for child in token.children or []:
        match child.type:
            case "text" | "code_inline":
                item: dict[str, Any] = {"type": "link" if href else "text", "text": child.content}
                if strong:
                    item["strong"] = True
                if em:
                    item["em"] = True
                if href:
                    item.update(href=href, external=external)
                out.append(item)
            case "softbreak" | "hardbreak":
                out.append({"type": "text", "text": " "})
            case "strong_open":
                strong = True
            case "strong_close":
                strong = False
            case "em_open":
                em = True
            case "em_close":
                em = False
            case "link_open":
                href = str(child.attrGet("href") or "")
                external = rules.check(file, where, href)
            case "link_close":
                href = None
            case _:
                raise ContentError(file, where, f"`{child.type}` is not allowed (only text, bold, italic and links)")
    return out


def _plain(inlines: list[dict[str, Any]]) -> str:
    return "".join(i["text"] for i in inlines)


def markdown_blocks(file: str, body: str, rules: LinkRules) -> tuple[list[dict[str, Any]], str]:
    if HTML_TAG.search(body):
        raise ContentError(file, "body", "raw HTML is not allowed")
    if len(body) > MAX_BODY_CHARS:
        raise ContentError(file, "body", f"the body is over {MAX_BODY_CHARS} characters")
    tokens = _md().parse(body)
    blocks: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        where = f"line {(t.map or [0])[0] + 1}"
        if t.type == "heading_open":
            level = int(t.tag[1])
            if level not in (2, 3):
                raise ContentError(file, where, "headings must be level 2 or 3")
            blocks.append({"type": "heading", "level": level, "inlines": _inlines(file, where, tokens[i + 1], rules)})
            i += 3
        elif t.type == "paragraph_open":
            blocks.append({"type": "paragraph", "inlines": _inlines(file, where, tokens[i + 1], rules)})
            i += 3
        elif t.type in ("bullet_list_open", "ordered_list_open"):
            close = t.type.replace("_open", "_close")
            items: list[list[dict[str, Any]]] = []
            i += 1
            while tokens[i].type != close:
                if tokens[i].type == "inline":
                    items.append(_inlines(file, where, tokens[i], rules))
                elif tokens[i].type in ("bullet_list_open", "ordered_list_open", "fence", "code_block"):
                    raise ContentError(file, where, "nested lists and code are not allowed")
                i += 1
            blocks.append({"type": "list", "ordered": t.type == "ordered_list_open", "items": items})
            i += 1
        elif t.type == "blockquote_open":
            inner = tokens[i + 2]
            m = re.match(r"^\[!(info|tip|warning)\]\s*", inner.content)
            if inner.type != "inline" or not m:
                raise ContentError(file, where, "a quote must start with [!info], [!tip] or [!warning]")
            inner.content = inner.content[m.end() :]
            if inner.children and inner.children[0].type == "text":
                inner.children[0].content = inner.children[0].content[m.end() :]
            blocks.append({"type": "callout", "tone": m.group(1), "inlines": _inlines(file, where, inner, rules)})
            while tokens[i].type != "blockquote_close":
                i += 1
            i += 1
        elif t.type == "table_open":
            header: list[list[dict[str, Any]]] = []
            rows: list[list[list[dict[str, Any]]]] = []
            in_head = False
            i += 1
            while tokens[i].type != "table_close":
                tt = tokens[i]
                if tt.type == "thead_open":
                    in_head = True
                elif tt.type == "thead_close":
                    in_head = False
                elif tt.type == "tr_open" and not in_head:
                    rows.append([])
                elif tt.type == "inline":
                    (header if in_head else rows[-1]).append(_inlines(file, where, tt, rules))
                i += 1
            if len(header) > 12 or len(rows) > 60:
                raise ContentError(file, where, "a table has up to 12 columns and 60 rows")
            blocks.append({"type": "table", "header": header, "rows": rows})
            i += 1
        else:
            raise ContentError(
                file, where, f"`{t.type}` is not allowed (headings, paragraphs, lists, [!tip] quotes, tables)"
            )
        if len(blocks) > MAX_BLOCKS:
            raise ContentError(file, "body", f"more than {MAX_BLOCKS} blocks")
    text_parts: list[str] = []
    for b in blocks:
        if "inlines" in b:
            text_parts.append(_plain(b["inlines"]))
        elif b["type"] == "list":
            text_parts += [_plain(x) for x in b["items"]]
        elif b["type"] == "table":
            text_parts += [_plain(c) for r in b["rows"] for c in r]
    return blocks, "\n".join(text_parts)


def split_front_matter(file: str, raw: str) -> tuple[dict[str, Any], str]:
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", raw, re.S)
    if not m:
        raise ContentError(file, "front matter", "the file must start with a --- block")
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as exc:
        raise ContentError(file, "front matter", f"not valid YAML: {exc}") from exc
    return meta, m.group(2)


def load_help_articles(ld: Loader) -> list[dict[str, Any]]:
    rules = ld.links()
    folder = ld.path("content/help")
    topics = {t["slug"] for t in load_help_topics(ld)}
    out: list[dict[str, Any]] = []
    slugs: set[str] = set()
    for path in sorted(folder.glob("*.md")):
        name = f"content/help/{path.name}"
        raw = path.read_text(encoding="utf-8")
        meta, body = split_front_matter(name, raw)
        slug = need(meta, "slug", name, "front matter")
        if not SLUG.match(slug) or slug in slugs:
            raise ContentError(name, "slug", "needs 3 to 80 letters, digits or dashes, and must be unique")
        slugs.add(slug)
        if meta.get("topic") not in topics:
            raise ContentError(name, "topic", "unknown topic")
        title = limit(name, "title", "title", no_html(name, "title", need(meta, "title", name, "front matter")), 120)
        summary = limit(
            name, "summary", "summary", no_html(name, "summary", need(meta, "summary", name, "front matter")), 240
        )
        if meta.get("audience", "both") not in ("buyer", "seller", "both"):
            raise ContentError(name, "audience", "buyer, seller or both")
        blocks, text = markdown_blocks(name, body, rules)
        out.append({
            "slug": slug, "topic_slug": meta["topic"], "title": title, "summary": summary, "blocks": blocks,
            "audience": meta.get("audience", "both"), "related": [str(x) for x in meta.get("related") or []],
            "sort": int(meta.get("sort", 100)), "status": meta.get("status", "published"),
            "reviewed_on": as_date(name, "reviewed_on", need(meta, "reviewed_on", name, "front matter", (str, date))),
            "body_text": text,
            "content_hash": hashlib.sha256(json.dumps([title, summary, blocks], sort_keys=True).encode()).hexdigest(),
        })  # fmt: skip
    for row in out:
        for rel in row["related"]:
            if rel not in slugs:
                raise ContentError("content/help", row["slug"], f"related article `{rel}` does not exist")
    return out


SPECS: tuple[Spec, ...] = (
    Spec("settings", SiteSetting, ("key",), load_settings, ("content/settings.yml",)),
    Spec("units", Unit, ("code",), load_units, ("data/units.yml",)),
    Spec("containers", ContainerType, ("code",), load_containers, ("data/containers.yml",)),
    Spec("ports", Port, ("unlocode",), load_ports, ("data/ports.yml",)),
    Spec("incoterms", Incoterm, ("code",), load_incoterms, ("content/incoterms.yml",)),
    Spec("hs_groups", HsGroup, ("slug",), load_hs_groups, ("data/hs_groups.yml",)),
    Spec("hs_parents", HsParent, ("code",), load_hs_parents, ("data/hs_parents.yml",)),
    Spec("hs_codes", HsCode, ("code6",), load_hs_codes, ("data/hs_codes.yml",)),
    Spec("hs_aliases", HsAlias, ("term", "code6"), load_hs_aliases, ("data/hs_aliases.yml",)),
    Spec("hs_notes", HsNote, ("scope_code", "country_code", "kind", "text"), load_hs_notes, ("data/hs_notes.yml",)),
    Spec("tariff_countries", TariffCountry, ("country_code",), load_tariff_countries, ("data/tariff_countries.yml",)),
    Spec("tariff_rates", TariffRate, ("country_code", "code6"), load_tariff_rates, ("data/tariff_rates.yml",)),
    Spec("glossary", GlossaryTerm, ("slug",), load_glossary, ("content/glossary.yml",)),
    Spec("faq", FaqItem, ("id",), load_faq, ("content/faq.yml",)),
    Spec("help_topics", HelpTopic, ("slug",), load_help_topics, ("content/help/topics.yml",)),
    Spec("help_articles", HelpArticle, ("slug",), load_help_articles, ("content/help", "content/links.yml")),
)
# `content_hash` is stored on the content tables for the doc's sync report; the others compare values directly.
STAMPED = {"glossary", "faq"}


def _norm(value: Any) -> Any:
    if isinstance(value, Decimal):
        return value.normalize()
    if isinstance(value, list | tuple):
        return [_norm(v) for v in value]
    return value


def _stamp(row: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()


async def apply_rows(session: AsyncSession, spec: Spec, rows: list[dict[str, Any]], prune: bool) -> Report:
    report = Report(spec.kind)
    model = spec.model
    columns = [
        c.key for c in model.__table__.columns
        if c.key not in ("updated_at", "search") and not (c.key == "id" and c.server_default is not None)
    ]  # fmt: skip
    if spec.kind in STAMPED:
        for row in rows:
            row["content_hash"] = _stamp({k: v for k, v in row.items() if k != "content_hash"})
    existing = {tuple(getattr(o, k) for k in spec.keys): o for o in (await session.execute(select(model))).scalars()}
    wanted: set[tuple[Any, ...]] = set()
    for row in rows:
        key = tuple(row[k] for k in spec.keys)
        wanted.add(key)
        current = existing.get(key)
        values = {c: row[c] for c in columns if c in row}
        if current is None:
            session.add(model(**values))
            report.added += 1
        elif any(_norm(getattr(current, c)) != _norm(v) for c, v in values.items()):
            for c, v in values.items():
                setattr(current, c, v)
            report.changed += 1
    for key, obj in existing.items():
        if key not in wanted:
            report.missing.append("/".join(str(k) for k in key))
            if prune:
                await session.delete(obj)
                report.removed += 1
    await session.flush()
    return report


async def sync(database: Database, root: Path, *, prune: bool = False, only: set[str] | None = None) -> list[Report]:
    """Runs every file type (or only some) in order. A file type that fails is rolled back and the sync stops there."""
    loader = Loader(root)
    reports: list[Report] = []
    for spec in SPECS:
        if only and spec.kind not in only:
            continue
        async with database.sessionmaker() as s, s.begin():
            run = ContentSyncRun(kind=spec.kind, files_hash=loader.digest(spec.files))
            s.add(run)
            await s.flush()
            run_id = run.id
        try:
            rows = spec.loader(loader)
            async with database.sessionmaker() as session, session.begin():
                report = await apply_rows(session, spec, rows, prune)
        except ContentError as exc:
            await _finish(database, run_id, "failed", Report(spec.kind), str(exc))
            raise
        report.files_hash = loader.digest(spec.files)
        await _finish(database, run_id, "ok", report, None)
        reports.append(report)
        log.info(
            "content_sync",
            kind=spec.kind,
            added=report.added,
            changed=report.changed,
            removed=report.removed,
            missing=len(report.missing),
        )
    return reports


async def _finish(database: Database, run_id: int, status: str, report: Report, error: str | None) -> None:
    async with database.sessionmaker() as s, s.begin():
        run = (await s.execute(select(ContentSyncRun).where(ContentSyncRun.id == run_id))).scalar_one()
        run.finished_at = datetime.now(UTC)
        run.status = status
        run.added, run.changed, run.removed = report.added, report.changed, report.removed
        run.error = error


async def verify(database: Database, root: Path) -> list[str]:
    """Kinds whose files on disk no longer match the last good sync (a failed or forgotten sync)."""
    loader = Loader(root)
    out: list[str] = []
    async with database.sessionmaker() as s, s.begin():
        for spec in SPECS:
            last = (
                await s.execute(
                    select(ContentSyncRun.files_hash)
                    .where(ContentSyncRun.kind == spec.kind, ContentSyncRun.status == "ok")
                    .order_by(ContentSyncRun.id.desc())
                    .limit(1)
                )
            ).scalar()
            if last != loader.digest(spec.files):
                out.append(spec.kind)
    return out


async def purge_missing(session: AsyncSession) -> int:
    """Not used by the web API: lets tests clear the reference tables in dependency order."""
    count = 0
    for model in (TariffRate, TariffCountry, HsAlias, HsNote, HsCode, HsParent, HsGroup):
        count += (await session.execute(delete(model))).rowcount or 0  # type: ignore[attr-defined]
    return count

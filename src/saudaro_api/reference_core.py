"""Reference data reads for Module 6 (docs/backend-module6.md sections 4.2, 4.3, 5.1 and 5.3): HS search, Incoterms,
glossary, FAQ, help and the options the calculator form needs. Everything here is read only except the counter
of searches that found nothing."""

import re
import time
import unicodedata
from datetime import date
from decimal import Decimal
from typing import Any

from cachetools import TTLCache
from sqlalchemy import ARRAY, Text, bindparam, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.errors import AppError
from saudaro_api.models_m6 import (
    ContainerType,
    ContentSyncRun,
    FaqItem,
    FxHistory,
    GlossaryTerm,
    HelpArticle,
    HelpSearchMiss,
    HelpTopic,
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
from saudaro_api.money import CURRENCIES

REF_TTL = 300
CHECK_EVERY = 60
MAX_HITS = 100
_cache: TTLCache[str, Any] = TTLCache(maxsize=256, ttl=REF_TTL)
_marker: dict[str, Any] = {"at": 0.0, "value": None}


def clear_cache() -> None:
    _cache.clear()
    _marker.update(at=0.0, value=None)


async def fresh(session: AsyncSession) -> None:
    """Drops the memory copy when a content sync or a rates refresh finished since it was filled (checked once a minute)."""
    now = time.monotonic()
    if now - _marker["at"] < CHECK_EVERY:
        return
    synced = (await session.execute(select(func.max(ContentSyncRun.finished_at)))).scalar()
    day = (await session.execute(select(func.max(FxHistory.day)))).scalar()
    value = (synced, day)
    if _marker["value"] is not None and _marker["value"] != value:
        _cache.clear()
    _marker.update(at=now, value=value)


async def cached(session: AsyncSession, key: str, load: Any) -> Any:
    await fresh(session)
    if key not in _cache:
        _cache[key] = await load()
    return _cache[key]


# ------------------------------------------------------------------ text helpers
def plain(text_in: str) -> str:
    """Lower case, no accents, single spaces. Letters, digits and dots stay."""
    folded = unicodedata.normalize("NFKD", text_in).encode("ascii", "ignore").decode()
    kept = re.sub(r"[^a-z0-9. ]+", " ", folded.lower())
    return re.sub(r"\s+", " ", kept).strip()


def search_query(raw: str) -> str:
    q = plain(raw)
    if not 2 <= len(q) <= 80:
        raise AppError(
            "SEARCH_QUERY_INVALID", "Type 2 to 80 characters to search.", 422,
            extra={"field_errors": [{"field": "q", "message": "Type 2 to 80 characters."}]},
        )  # fmt: skip
    return q


def like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def hs_code_digits(raw: str) -> str | None:
    digits = re.sub(r"[\s.]", "", raw)
    return digits if re.fullmatch(r"\d{6}", digits) else None


def hs_not_found() -> AppError:
    return AppError("HS_NOT_FOUND", "We could not find that HS code.", 404)


# ------------------------------------------------------------------ HS search
def _duty_out(row: Any) -> dict[str, Any] | None:
    if row is None or row.duty_pct is None:
        return None
    return {
        "country": row.country_code, "pct": format(row.duty_pct.normalize(), "f"), "checked_on": row.checked_on.isoformat(),
        **({"note": row.rate_note} if row.rate_note else {}),
    }  # fmt: skip


async def _duties(session: AsyncSession, codes: list[str], country: str | None) -> dict[tuple[str, str], Any]:
    if not codes:
        return {}
    stmt = (
        select(TariffRate)
        .join(TariffCountry, TariffCountry.country_code == TariffRate.country_code)
        .where(TariffRate.code6.in_(codes), TariffCountry.active.is_(True))
    )
    if country:
        stmt = stmt.where(TariffRate.country_code == country)
    return {(r.code6, r.country_code): r for r in (await session.execute(stmt)).scalars()}


_TEXT_SEARCH = text(
    """
    WITH q AS (SELECT websearch_to_tsquery('english', app.f_unaccent(:q)) AS tq),
    alias_score AS (
      SELECT a.code6,
             max(CASE WHEN a.term = ANY(:tokens) OR :q = a.term THEN 3
                      WHEN a.term LIKE ANY(:prefixes) THEN 2
                      WHEN app.similarity(a.term, :q) > 0.35 THEN 1.5
                      ELSE 0 END) * max(a.weight) AS score
        FROM app.hs_aliases a GROUP BY a.code6)
    SELECT c.code6, c.description, c.plain_words, c.examples, c.group_slug,
           coalesce(s.score, 0) + ts_rank(c.search, q.tq) * 2
             + CASE WHEN app.similarity(c.description, :q) > 0.3 THEN app.similarity(c.description, :q) ELSE 0 END AS score
      FROM app.hs_codes c CROSS JOIN q
      LEFT JOIN alias_score s ON s.code6 = c.code6
     WHERE (CAST(:group AS text) IS NULL OR c.group_slug = CAST(:group AS text))
       AND (c.search @@ q.tq OR coalesce(s.score, 0) > 0 OR app.similarity(c.description, :q) > 0.3)
     ORDER BY score DESC, c.code6
     LIMIT :cap
    """
).bindparams(bindparam("tokens", type_=ARRAY(Text)), bindparam("prefixes", type_=ARRAY(Text)))


async def hs_search(
    session: AsyncSession, raw: str, group: str | None, country: str | None, limit: int
) -> dict[str, Any]:
    rows: list[Any]
    if not raw.strip() and group:
        # No words typed, only a product group picked: list the codes of that group.
        stmt = (
            select(HsCode.code6, HsCode.description, HsCode.plain_words, HsCode.examples, HsCode.group_slug)
            .where(HsCode.group_slug == group)
            .order_by(HsCode.code6)
            .limit(MAX_HITS)
        )
        rows = list((await session.execute(stmt)).all())
        duties = await _duties(session, [r.code6 for r in rows[:limit]], country)
        items = [
            {
                "code": r.code6, "description": r.description, "plain_words": r.plain_words, "examples": list(r.examples or []),
                "group": r.group_slug, "duty": _duty_out(duties.get((r.code6, country))) if country else None,
            }
            for r in rows[:limit]
        ]  # fmt: skip
        return {"query": "", "total": len(rows), "items": items}
    q = search_query(raw)
    digits = re.sub(r"[.\s]", "", q)
    if re.fullmatch(r"[0-9.]+", q) and 2 <= len(digits) <= 6:
        stmt = (
            select(HsCode.code6, HsCode.description, HsCode.plain_words, HsCode.examples, HsCode.group_slug)
            .where(HsCode.code6.like(like_escape(digits) + "%", escape="\\"))
            .order_by(HsCode.code6)
            .limit(MAX_HITS)
        )
        if group:
            stmt = stmt.where(HsCode.group_slug == group)
        rows = list((await session.execute(stmt)).all())
    else:
        tokens = [t for t in q.split(" ") if len(t) >= 2] or [q]
        result = await session.execute(
            _TEXT_SEARCH,
            {
                "q": q,
                "tokens": tokens,
                "prefixes": [like_escape(t) + "%" for t in tokens],
                "group": group,
                "cap": MAX_HITS,
            },
        )
        rows = list(result.all())
    duties = await _duties(session, [r.code6 for r in rows[:limit]], country)
    items = [
        {
            "code": r.code6, "description": r.description, "plain_words": r.plain_words, "examples": list(r.examples or []),
            "group": r.group_slug, "duty": _duty_out(duties.get((r.code6, country))) if country else None,
        }
        for r in rows[:limit]
    ]  # fmt: skip
    return {"query": q, "total": len(rows), "items": items}


async def hs_suggest(session: AsyncSession, raw: str) -> dict[str, Any]:
    found = await hs_search(session, raw, None, None, 5)
    return {"items": [{"code": i["code"], "description": i["description"]} for i in found["items"]]}


async def note_miss(session: AsyncSession, query: str) -> None:
    """A search that found nothing is counted, so staff can see what to write next. No user data is kept."""
    if len(query) < 3:
        return
    stmt = pg_insert(HelpSearchMiss).values(norm_query=query[:80], count=1, last_seen=date.today())
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[HelpSearchMiss.norm_query],
            set_={"count": HelpSearchMiss.count + 1, "last_seen": stmt.excluded.last_seen},
        )
    )


async def hs_groups(session: AsyncSession) -> dict[str, Any]:
    rows = (await session.execute(select(HsGroup).order_by(HsGroup.sort))).scalars().all()
    return {"items": [{"slug": g.slug, "label": g.label, "chapters": list(g.chapters)} for g in rows]}


async def hs_detail(session: AsyncSession, raw_code: str, country: str | None) -> dict[str, Any]:
    digits = hs_code_digits(raw_code)
    if digits is None:
        raise hs_not_found()
    code = (await session.execute(select(HsCode).where(HsCode.code6 == digits))).scalar_one_or_none()
    if code is None:
        raise hs_not_found()
    parents = {
        p.code: p
        for p in (
            await session.execute(select(HsParent).where(HsParent.code.in_([code.chapter, code.heading])))
        ).scalars()
    }
    parts = [
        {"level": "chapter", "code": code.chapter, "title": parents[code.chapter].title if code.chapter in parents else ""},
        {"level": "heading", "code": code.heading, "title": parents[code.heading].title if code.heading in parents else ""},
        {"level": "subheading", "code": code.code6, "title": code.description},
    ]  # fmt: skip
    duties = await _duties(session, [digits], None)
    names = {
        c.country_code: c
        for c in (await session.execute(select(TariffCountry).where(TariffCountry.active.is_(True)))).scalars()
    }
    duty_rows = [_duty_out(r) for (_, cc), r in sorted(duties.items(), key=lambda kv: kv[0][1]) if cc in names]
    scopes = [digits, code.heading, code.chapter]
    notes = (
        await session.execute(
            select(HsNote)
            .where(HsNote.scope_code.in_(scopes), (HsNote.country_code.is_(None)) | (HsNote.country_code == country))
            .order_by(HsNote.sort)
        )
    ).scalars().all()  # fmt: skip

    def pick(kind: str) -> list[str]:
        of_kind = [n for n in notes if n.kind == kind]
        for scope in scopes:  # most specific scope wins
            hit = [n.text for n in of_kind if n.scope_code == scope]
            if hit:
                return hit
        return []

    edition = code.edition
    return {
        "code": code.code6, "parts": parts, "plain_words": code.plain_words, "examples": list(code.examples or []),
        "duties": [d for d in duty_rows if d], "documents": pick("document"), "checks": pick("check"), "edition": edition,
        "national_digits_note": "The first 6 digits are the same in every country.",
    }  # fmt: skip


# ------------------------------------------------------------------ options and small lists
async def incoterms_out(session: AsyncSession) -> dict[str, Any]:
    rows = (await session.execute(select(Incoterm).order_by(Incoterm.sort))).scalars().all()
    return {
        "items": [
            {
                "code": r.code, "name": r.name, "edition": r.edition, "group": r.group_letter, "sea_only": r.sea_only,
                "summary": r.summary, "good_for": r.good_for, "risk_passes": r.risk_passes, "stages": r.stages, "rule": r.calc_rule,
            }
            for r in rows
        ]
    }  # fmt: skip


async def countries_out(session: AsyncSession) -> dict[str, Any]:
    rows = (
        (
            await session.execute(
                select(TariffCountry).where(TariffCountry.active.is_(True)).order_by(TariffCountry.name)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "country": c.country_code, "name": c.name, "tax_label": c.tax_label, "tax_rate": format(c.tax_rate.normalize(), "f"),
                "basis": c.valuation_basis, "checked_on": c.checked_on.isoformat(), "source_url": c.source_url,
            }
            for c in rows
        ]
    }  # fmt: skip


async def units_out(session: AsyncSession) -> list[dict[str, Any]]:
    rows = (await session.execute(select(Unit).order_by(Unit.kind, Unit.code))).scalars().all()
    return [{"code": u.code, "label": u.label, "kind": u.kind, "weight": u.to_tonne is not None} for u in rows]


async def containers_out(session: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        (await session.execute(select(ContainerType).order_by(ContainerType.payload_t, ContainerType.code)))
        .scalars()
        .all()
    )
    return [{"code": c.code, "label": c.label, "payload_t": format(c.payload_t.normalize(), "f")} for c in rows]


async def ports_search(session: AsyncSession, raw: str | None, kind: str, limit: int) -> dict[str, Any]:
    stmt = select(Port).order_by(Port.name).limit(limit)
    if kind == "sea":
        stmt = stmt.where(Port.is_sea.is_(True))
    elif kind == "air":
        stmt = stmt.where(Port.is_air.is_(True))
    if raw:
        q = plain(raw)
        if q:
            stmt = stmt.where(
                (func.app.f_unaccent(func.lower(Port.name)).like(like_escape(q) + "%", escape="\\"))
                | (Port.unlocode.ilike(like_escape(q) + "%", escape="\\"))
                | (func.app.similarity(func.app.f_unaccent(func.lower(Port.name)), q) > 0.3)
            )
    rows = (await session.execute(stmt)).scalars().all()
    return {
        "items": [
            {"unlocode": p.unlocode, "name": p.name, "country": p.country_code, "sea": p.is_sea, "air": p.is_air}
            for p in rows
        ]
    }


async def fx_latest(session: AsyncSession) -> tuple[date | None, dict[str, Decimal]]:
    day = (await session.execute(select(func.max(FxHistory.day)))).scalar()
    if day is None:
        return None, {}
    rows = (await session.execute(select(FxHistory.currency, FxHistory.per_usd).where(FxHistory.day == day))).all()
    rates = {r.currency: r.per_usd for r in rows}
    rates["USD"] = Decimal(1)
    return day, rates


async def settings_map(session: AsyncSession) -> dict[str, Any]:
    return {r.key: r.value for r in (await session.execute(select(SiteSetting))).scalars()}


async def site_config(session: AsyncSession) -> dict[str, Any]:
    s = await settings_map(session)
    numbers = (
        "dispute_open_days", "dispute_reply_days", "dispute_review_days", "verification_review_days_min", "verification_review_days_max",
    )  # fmt: skip
    return {
        "support": {
            "whatsapp": s.get("support_whatsapp"), "email": s.get("support_email"), "phone": s.get("support_phone"),
            "hours_text": s.get("support_hours_text"), "reply_time_text": s.get("reply_time_text"),
        },
        "numbers": {k: s.get(k) for k in numbers},
        "editions": {"incoterms": s.get("incoterms_edition"), "hs": s.get("hs_edition")},
        "incoterms_note": s.get("incoterms_note"),
        "guides_reviewed_on": s.get("guides_reviewed_on"),
        "cookie_notice_version": s.get("cookie_notice_version", 1),
    }  # fmt: skip


async def fx_out(session: AsyncSession, today: date) -> dict[str, Any]:
    day, rates = await fx_latest(session)
    if day is None:
        raise AppError("FX_UNAVAILABLE", "Exchange rates are not available right now.", 503)
    return {
        "day": day.isoformat(),
        "stale": (today - day).days > 3,
        "rates": {c: format(rates[c].normalize(), "f") for c in CURRENCIES if c in rates},
    }  # fmt: skip


# ------------------------------------------------------------------ guides, glossary, FAQ, help
async def glossary_out(session: AsyncSession, letter: str | None, raw: str | None) -> dict[str, Any]:
    stmt = (
        select(GlossaryTerm).where(GlossaryTerm.status == "published").order_by(GlossaryTerm.letter, GlossaryTerm.term)
    )
    if letter:
        stmt = stmt.where(GlossaryTerm.letter == letter.upper())
    if raw:
        stmt = stmt.where(
            text("glossary_terms.search @@ websearch_to_tsquery('english', app.f_unaccent(:sq))").bindparams(
                sq=search_query(raw)
            )
        )
    rows = (await session.execute(stmt)).scalars().all()
    groups: dict[str, list[dict[str, Any]]] = {}
    for t in rows:
        groups.setdefault(t.letter, []).append(_term_out(t))
    return {"letters": [{"letter": k, "terms": v} for k, v in groups.items()]}


def _term_out(t: GlossaryTerm) -> dict[str, Any]:
    return {
        "slug": t.slug,
        "term": t.term,
        "definition": t.definition,
        "aliases": list(t.aliases or []),
        "related": list(t.related or []),
    }


async def glossary_term(session: AsyncSession, slug: str) -> dict[str, Any]:
    key = slug.strip().lower()
    row = (
        await session.execute(select(GlossaryTerm).where(GlossaryTerm.slug == key, GlossaryTerm.status == "published"))
    ).scalar_one_or_none()
    if row is None:  # an alias opens the same entry (about 60 terms, so a scan in memory is cheap)
        wanted = plain(key)
        everyone = (
            (await session.execute(select(GlossaryTerm).where(GlossaryTerm.status == "published"))).scalars().all()
        )
        row = next((t for t in everyone if wanted in {plain(a) for a in (t.aliases or [])} | {plain(t.term)}), None)
    if row is None:
        raise AppError("NOT_FOUND", "We could not find that term.", 404)
    return {**_term_out(row), "canonical_slug": row.slug}


async def faqs_out(session: AsyncSession, topic: str | None) -> dict[str, Any]:
    stmt = select(FaqItem).where(FaqItem.status == "published").order_by(FaqItem.topic, FaqItem.sort)
    if topic:
        stmt = stmt.where(FaqItem.topic == topic)
    rows = (await session.execute(stmt)).scalars().all()
    return {"items": [{"id": f.id, "topic": f.topic, "question": f.question, "answer": f.answer} for f in rows]}


async def help_topics_out(session: AsyncSession) -> dict[str, Any]:
    topics = (await session.execute(select(HelpTopic).order_by(HelpTopic.sort))).scalars().all()
    arts = (
        await session.execute(
            select(HelpArticle.slug, HelpArticle.topic_slug, HelpArticle.title, HelpArticle.audience)
            .where(HelpArticle.status == "published")
            .order_by(HelpArticle.sort, HelpArticle.title)
        )
    ).all()
    return {
        "items": [
            {
                "slug": t.slug, "title": t.title, "blurb": t.blurb, "audience": t.audience,
                "articles": [{"slug": a.slug, "title": a.title, "audience": a.audience} for a in arts if a.topic_slug == t.slug],
            }
            for t in topics
        ]
    }  # fmt: skip


async def help_article(session: AsyncSession, slug: str) -> dict[str, Any]:
    art = (
        await session.execute(select(HelpArticle).where(HelpArticle.slug == slug, HelpArticle.status == "published"))
    ).scalar_one_or_none()
    if art is None:
        raise AppError("NOT_FOUND", "We could not find that article.", 404)
    related = (
        await session.execute(
            select(HelpArticle.slug, HelpArticle.title).where(
                HelpArticle.slug.in_(art.related or []), HelpArticle.status == "published"
            )
        )
    ).all()
    topic = (await session.execute(select(HelpTopic).where(HelpTopic.slug == art.topic_slug))).scalar_one_or_none()
    return {
        "slug": art.slug, "title": art.title, "summary": art.summary, "blocks": art.blocks, "audience": art.audience,
        "reviewed_on": art.reviewed_on.isoformat() if art.reviewed_on else None,
        "topic": {"slug": topic.slug, "title": topic.title} if topic else None,
        "related": [{"slug": r.slug, "title": r.title} for r in related],
    }  # fmt: skip


_HEAD = "StartSel=[[, StopSel=]], MaxWords=24, MinWords=10, MaxFragments=1"
_HELP_SEARCH = text(
    """
    WITH q AS (SELECT websearch_to_tsquery('english', app.f_unaccent(:q)) AS tq)
    SELECT 'article' AS kind, a.slug AS key, a.title AS title,
           ts_headline('english', a.summary || ' ' || a.body_text, q.tq, :opts) AS snippet, ts_rank(a.search, q.tq) AS rank
      FROM app.help_articles a, q WHERE a.status = 'published' AND a.search @@ q.tq
    UNION ALL
    SELECT 'faq', f.id, f.question, ts_headline('english', f.answer, q.tq, :opts), ts_rank(f.search, q.tq)
      FROM app.faq_items f, q WHERE f.status = 'published' AND f.search @@ q.tq
    UNION ALL
    SELECT 'term', g.slug, g.term, ts_headline('english', g.definition, q.tq, :opts), ts_rank(g.search, q.tq)
      FROM app.glossary_terms g, q WHERE g.status = 'published' AND g.search @@ q.tq
    ORDER BY rank DESC, title LIMIT 20
    """
)


async def help_search(session: AsyncSession, raw: str) -> dict[str, Any]:
    q = search_query(raw)
    rows = (await session.execute(_HELP_SEARCH, {"q": q, "opts": _HEAD})).all()
    if not rows:
        await note_miss(session, q)
    paths = {"article": "/help/{}", "faq": "/faqs#{}", "term": "/guides/glossary/{}"}
    return {
        "query": q,
        "items": [{"kind": r.kind, "title": r.title, "snippet": r.snippet, "path": paths[r.kind].format(r.key)} for r in rows],
    }  # fmt: skip


async def content_index(session: AsyncSession) -> dict[str, Any]:
    arts = (
        await session.execute(select(HelpArticle.slug, HelpArticle.updated_at).where(HelpArticle.status == "published"))
    ).all()
    terms = (
        await session.execute(
            select(GlossaryTerm.slug, GlossaryTerm.updated_at).where(GlossaryTerm.status == "published")
        )
    ).all()
    return {
        "items": [{"path": f"/help/{a.slug}", "changed": a.updated_at.date().isoformat()} for a in arts]
        + [{"path": f"/guides/glossary/{t.slug}", "changed": t.updated_at.date().isoformat()} for t in terms]
    }  # fmt: skip

"""Public reference routes (docs/backend-module6.md section 6): no login, no cookies, rate limited by caller address,
cached with Cache-Control and a weak ETag. They only read the reference tables, except the search miss counter."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from saudaro_api import ratelimit
from saudaro_api import reference_core as rc
from saudaro_api.access import throttle_subject
from saudaro_api.deps import DbSession, Svc, client_ip
from saudaro_api.errors import AppError
from saudaro_api.httpcache import cached_json

HOUR, DAY, FIVE_MIN = 3600, 86_400, 300


def limited(limit: ratelimit.Limit):  # type: ignore[no-untyped-def]
    async def check(request: Request, svc: Svc) -> None:
        await throttle_subject(svc, limit, client_ip(request) or "unknown")

    return Depends(check)


router = APIRouter(prefix="/v1/public", tags=["public-reference"])
Country = Annotated[str | None, Query(pattern=r"^[A-Z]{2}$")]
Search = Annotated[str, Query(min_length=1, max_length=200)]


def today() -> "datetime":
    return datetime.now(UTC)


@router.get("/site-config", dependencies=[limited(ratelimit.REF_READ)])
async def site_config(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.cached(session, "site", lambda: rc.site_config(session)), FIVE_MIN)


@router.get("/fx-rates", dependencies=[limited(ratelimit.REF_READ)])
async def fx_rates(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.fx_out(session, today().date()), FIVE_MIN)


@router.get("/incoterms", dependencies=[limited(ratelimit.REF_READ)])
async def incoterms(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.cached(session, "incoterms", lambda: rc.incoterms_out(session)), HOUR)


@router.get("/glossary", dependencies=[limited(ratelimit.REF_SEARCH)])
async def glossary(
    request: Request,
    session: DbSession,
    letter: Annotated[str | None, Query(pattern=r"^[A-Za-z]$")] = None,
    q: Search | None = None,
) -> Response:
    if q is None and letter is None:
        return cached_json(
            request, await rc.cached(session, "glossary", lambda: rc.glossary_out(session, None, None)), HOUR
        )
    return cached_json(request, await rc.glossary_out(session, letter, q), HOUR)


@router.get("/glossary/{slug}", dependencies=[limited(ratelimit.REF_READ)])
async def glossary_term(slug: str, request: Request, session: DbSession) -> Response:
    if not 1 <= len(slug) <= 80:
        raise AppError("NOT_FOUND", "We could not find that term.", 404)
    return cached_json(request, await rc.glossary_term(session, slug), HOUR)


@router.get("/faqs", dependencies=[limited(ratelimit.REF_READ)])
async def faqs(
    request: Request,
    session: DbSession,
    topic: Annotated[Literal["buyers", "sellers", "payments", "shipping"] | None, Query()] = None,
) -> Response:
    return cached_json(request, await rc.faqs_out(session, topic), HOUR)


@router.get("/help/topics", dependencies=[limited(ratelimit.REF_READ)])
async def help_topics(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.cached(session, "help_topics", lambda: rc.help_topics_out(session)), HOUR)


@router.get("/help/search", dependencies=[limited(ratelimit.REF_SEARCH)])
async def help_search(request: Request, session: DbSession, q: Search) -> Response:
    return cached_json(request, await rc.help_search(session, q), 60)


@router.get("/help/articles/{slug}", dependencies=[limited(ratelimit.REF_READ)])
async def help_article(
    slug: Annotated[str, Path(pattern=r"^[a-z0-9-]{3,80}$")], request: Request, session: DbSession
) -> Response:
    return cached_json(request, await rc.help_article(session, slug), HOUR)


@router.get("/hs/groups", dependencies=[limited(ratelimit.REF_READ)])
async def hs_groups(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.cached(session, "hs_groups", lambda: rc.hs_groups(session)), DAY)


@router.get("/hs/search", dependencies=[limited(ratelimit.REF_SEARCH)])
async def hs_search(
    request: Request, session: DbSession, group: Annotated[str | None, Query(pattern=r"^[a-z0-9-]{2,40}$")] = None,
    country: Country = None, limit: Annotated[int, Query(ge=1, le=25)] = 10,
    q: Annotated[str, Query(max_length=200)] = "",
) -> Response:  # fmt: skip
    if not q.strip() and not group:
        raise HTTPException(422, "Type a word or pick a product group.")
    found = await rc.hs_search(session, q, group, country, limit)
    if q.strip() and not found["items"]:
        await rc.note_miss(session, found["query"])
    return cached_json(request, found, 300)


@router.get("/hs/suggest", dependencies=[limited(ratelimit.REF_SEARCH)])
async def hs_suggest(request: Request, session: DbSession, q: Search) -> Response:
    return cached_json(request, await rc.hs_suggest(session, q), 300)


@router.get("/hs/{code}", dependencies=[limited(ratelimit.REF_SEARCH)])
async def hs_detail(
    code: Annotated[str, Path(min_length=6, max_length=8)],
    request: Request,
    session: DbSession,
    country: Country = None,
) -> Response:
    return cached_json(request, await rc.hs_detail(session, code, country), HOUR)


@router.get("/tariffs/countries", dependencies=[limited(ratelimit.REF_READ)])
async def tariff_countries(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.cached(session, "countries", lambda: rc.countries_out(session)), DAY)


@router.get("/ports", dependencies=[limited(ratelimit.REF_SEARCH)])
async def ports(
    request: Request, session: DbSession, q: Annotated[str | None, Query(max_length=80)] = None,
    kind: Annotated[Literal["sea", "air", "any"], Query()] = "any", limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> Response:  # fmt: skip
    return cached_json(request, await rc.ports_search(session, q, kind, limit), 300)


@router.get("/content-index", dependencies=[limited(ratelimit.REF_READ)])
async def content_index(request: Request, session: DbSession) -> Response:
    return cached_json(request, await rc.content_index(session), HOUR)

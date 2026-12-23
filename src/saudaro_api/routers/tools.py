"""Landed cost tool, prefills, saved estimates, preferences and consent (docs/backend-module6.md section 6)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import select, update

from saudaro_api import ratelimit, tools_core
from saudaro_api.access import throttle_subject
from saudaro_api.deps import AnyMember, DbSession, SignedIn, Svc, client_ip, request_id
from saudaro_api.errors import AppError
from saudaro_api.httpcache import cached_json, private_json
from saudaro_api.models import Profile
from saudaro_api.models_m6 import UserConsent
from saudaro_api.routers.public_ref import limited
from saudaro_api.schemas_m6 import CalcIn, ConsentIn, EstimateIn, PrefillIn, PrefsIn
from saudaro_api.security import keyed_hash

HOUR = 3600
public = APIRouter(prefix="/v1/public/tools", tags=["tools"])
signed = APIRouter(prefix="/v1", tags=["tools"])
EstimateId = Annotated[str, Path(pattern=r"^[0-9a-fA-F-]{36}$")]
SAVE_ROLES = ("owner", "admin", "sales")
ADMIN_ROLES = ("owner", "admin")


def _now() -> datetime:
    return datetime.now(UTC)


@public.get("/landed-cost/options", dependencies=[limited(ratelimit.REF_READ)])
async def options(request: Request, session: DbSession) -> Response:
    return cached_json(request, await tools_core.options(session), HOUR)


@public.post("/landed-cost/calculate", dependencies=[limited(ratelimit.LANDED_CALC)])
async def calculate(body: CalcIn, request: Request, session: DbSession, svc: Svc) -> Response:
    now = _now()
    result = await tools_core.run_calculation(session, body, now.date())
    await tools_core.count_use(session, svc.settings.hash_secret, client_ip(request) or "unknown", now.date())
    return private_json({**result, "request_id": request_id(request)})


@public.post("/prefills", dependencies=[limited(ratelimit.PREFILL_MAKE)])
async def make_prefill(body: PrefillIn, session: DbSession) -> Response:
    return private_json(await tools_core.make_prefill(session, body), 201)


@signed.get("/prefills/{token}")
async def read_prefill(
    token: Annotated[str, Path(min_length=22, max_length=22, pattern=r"^[A-Za-z0-9_-]+$")],
    session: DbSession,
    user: SignedIn,
) -> Response:
    _ = user
    return private_json(await tools_core.read_prefill(session, token))


# ---- preferences and consent (any signed in user, no company needed)
@signed.get("/me/preferences")
async def get_preferences(session: DbSession, user: SignedIn) -> Response:
    value = (await session.execute(select(Profile.display_currency).where(Profile.id == user.id))).scalar_one_or_none()
    return private_json({"display_currency": value})


@signed.put("/me/preferences")
async def put_preferences(body: PrefsIn, session: DbSession, user: SignedIn) -> Response:
    value = body.display_currency or "USD"
    await session.execute(update(Profile).where(Profile.id == user.id).values(display_currency=value))
    return private_json({"display_currency": value})


@signed.put("/me/consent")
async def put_consent(body: ConsentIn, session: DbSession, user: SignedIn) -> Response:
    session.add(UserConsent(user_id=user.id, version=body.version, choice=body.choice))
    return private_json({"version": body.version, "choice": body.choice})


# ---- saved estimates (company wide; the company comes from the membership)
@signed.post("/me/landed-cost-estimates")
async def save_estimate(body: EstimateIn, session: DbSession, member: AnyMember) -> Response:
    if member.role not in SAVE_ROLES:
        raise AppError("FORBIDDEN", "Your role does not allow this action.", 403)
    return private_json(
        await tools_core.save_estimate(
            session, member.user_id, member.company_id, body.name, body.inputs, _now().date()
        ),
        201,
    )


@signed.get("/me/landed-cost-estimates")
async def list_estimates(
    session: DbSession, member: AnyMember, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> Response:
    return private_json(await tools_core.list_estimates(session, member.company_id, limit))


@signed.get("/me/landed-cost-estimates/{estimate_id}")
async def get_estimate(estimate_id: EstimateId, session: DbSession, member: AnyMember) -> Response:
    return private_json(
        tools_core.estimate_out(await tools_core.get_estimate(session, member.company_id, estimate_id), detail=True)
    )


@signed.delete("/me/landed-cost-estimates/{estimate_id}", status_code=204)
async def delete_estimate(estimate_id: EstimateId, session: DbSession, member: AnyMember) -> Response:
    await tools_core.delete_estimate(
        session, member.company_id, estimate_id, member.user_id, member.role in ADMIN_ROLES
    )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


_ = (Depends, throttle_subject, Svc, keyed_hash)

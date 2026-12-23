"""One place that answers "may this company do X now" (docs/backend-module5.md sections 4, 6.2 and 8).

Other modules call `plan_of`, `check` and `consume` (and the two small helpers below) and never read the plan
tables. A plan is the best active grant; a company with no grant is on Starter. Counting is atomic.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.errors import AppError
from saudaro_api.models import CompanyMember, Invitation
from saudaro_api.models_m2 import Product
from saudaro_api.models_m5 import Plan, PlanGrant

GRACE_DAYS = 14
PLAN_ORDER = ("starter", "pro", "business")
COUNTED = {"quotes": "quotes_month", "invoices": "invoices_month"}


@dataclass(frozen=True)
class PlanInfo:
    code: str
    name: str
    limits: dict[str, Any]
    features: dict[str, Any]
    search_boost: int
    source: str
    ends_at: datetime | None
    grace_until: datetime | None = None
    grants: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Allowance:
    allowed: bool
    limit: int | None
    used: int
    resets_on: date


def _now() -> datetime:
    return datetime.now(UTC)


def month_start(now: datetime | None = None) -> date:
    n = now or _now()
    return date(n.year, n.month, 1)


def next_reset(now: datetime | None = None) -> date:
    first = month_start(now)
    return date(first.year + (first.month == 12), first.month % 12 + 1, 1)


def plan_limit_error(limit: int | None, used: int, what: str, **extra: Any) -> AppError:
    return AppError(
        "PLAN_LIMIT",
        f"Your plan allows {limit} {what}. Upgrade to add more.",
        402,
        extra={"limit": limit, "used": used, "resets_on": str(next_reset()), **extra},
    )


async def _plans(session: AsyncSession) -> dict[str, Plan]:
    return {p.code: p for p in (await session.execute(select(Plan))).scalars()}


async def plan_of(session: AsyncSession, company_id: str, *, now: datetime | None = None) -> PlanInfo:
    """The effective plan: the best grant that is active now, else Starter. A grant that ended less than 14 days
    ago keeps the limits of Starter for new work but is reported as `grace_until` so nothing is paused yet."""
    at = now or _now()
    plans = await _plans(session)
    grants = (
        (
            await session.execute(
                select(PlanGrant)
                .where(PlanGrant.company_id == company_id, PlanGrant.starts_at <= at)
                .order_by(PlanGrant.starts_at.desc())
            )
        )
        .scalars()
        .all()
    )
    active = [g for g in grants if g.ends_at is None or g.ends_at > at]
    best = max(active, key=lambda g: PLAN_ORDER.index(g.plan_code), default=None)
    ended = [g for g in grants if g.ends_at is not None and g.ends_at <= at]
    grace = None
    if best is None and ended:
        last_end = max(g.ends_at for g in ended if g.ends_at)
        if last_end + timedelta(days=GRACE_DAYS) > at:
            grace = last_end + timedelta(days=GRACE_DAYS)
    plan = plans[best.plan_code if best else "starter"]
    return PlanInfo(
        plan.code, plan.name, dict(plan.limits), dict(plan.features), plan.search_boost,
        best.source if best else "launch", best.ends_at if best else None, grace,
        [
            {"id": g.id, "plan_code": g.plan_code, "source": g.source, "starts_at": g.starts_at, "ends_at": g.ends_at}
            for g in active
        ],
    )  # fmt: skip


async def used_this_month(session: AsyncSession, company_id: str, key: str) -> int:
    row = (
        await session.execute(
            text("SELECT used FROM app.usage_counters WHERE company_id = :c AND key = :k AND period_start = :p"),
            {"c": company_id, "k": key, "p": month_start()},
        )
    ).first()
    return int(row[0]) if row else 0


async def check(session: AsyncSession, company_id: str, key: str) -> Allowance:
    limit = (await plan_of(session, company_id)).limits.get(COUNTED[key])
    used = await used_this_month(session, company_id, key)
    return Allowance(limit is None or used < limit, limit, used, next_reset())


async def consume(session: AsyncSession, company_id: str, key: str) -> int:
    """Counts one use in the caller's transaction. The conditional upsert cannot pass the limit even when fifty
    requests arrive together; if it changes no row the answer is PLAN_LIMIT. Unlimited plans count nothing."""
    limit = (await plan_of(session, company_id)).limits.get(COUNTED[key])
    if limit is None:
        return await used_this_month(session, company_id, key)
    row = (
        await session.execute(
            text(
                "INSERT INTO app.usage_counters (company_id, key, period_start, used) VALUES (:c, :k, :p, 1) "
                "ON CONFLICT (company_id, key, period_start) DO UPDATE SET used = app.usage_counters.used + 1 "
                "WHERE app.usage_counters.used < :lim RETURNING used"
            ),
            {"c": company_id, "k": key, "p": month_start(), "lim": int(limit)},
        )
    ).first()
    if row is None:
        used = await used_this_month(session, company_id, key)
        raise plan_limit_error(int(limit), used, "this month")
    return int(row[0])


async def listings_used(session: AsyncSession, company_id: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).where(
                    Product.company_id == company_id, Product.status == "published", Product.paused_by_plan.is_(False)
                )
            )
        ).scalar_one()
    )


async def check_listings(session: AsyncSession, company_id: str, adding: int = 1) -> int | None:
    """Raises LISTING_LIMIT when `adding` more live products would pass the plan; returns how many are left."""
    limit = (await plan_of(session, company_id)).limits.get("listings")
    if limit is None:
        return None
    used = await listings_used(session, company_id)
    left = max(0, int(limit) - used)
    if adding > left:
        raise AppError(
            "LISTING_LIMIT",
            f"Your plan allows {limit} listings. Upgrade or choose which to publish.",
            402,
            extra={"limit": int(limit), "used": used, "can_publish": left},
        )
    return left


async def seats_used(session: AsyncSession, company_id: str) -> int:
    members = (
        await session.execute(
            select(func.count()).where(CompanyMember.company_id == company_id, CompanyMember.status == "active")
        )
    ).scalar_one()
    open_invites = (
        await session.execute(
            select(func.count()).where(
                Invitation.company_id == company_id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                or_(Invitation.expires_at.is_(None), Invitation.expires_at > func.now()),
            )
        )
    ).scalar_one()
    return int(members) + int(open_invites)


async def check_seats(session: AsyncSession, company_id: str) -> None:
    limit = (await plan_of(session, company_id)).limits.get("team_seats")
    if limit is None:
        return
    used = await seats_used(session, company_id)
    if used >= int(limit):
        raise AppError(
            "SEAT_LIMIT",
            f"Your plan allows {limit} team seats. Upgrade to invite more people.",
            402,
            extra={"limit": int(limit), "used": used},
        )


async def require_feature(session: AsyncSession, company_id: str, feature: str) -> PlanInfo:
    info = await plan_of(session, company_id)
    if not info.features.get(feature):
        raise AppError("PLAN_FEATURE", "This is not part of your plan.", 403, extra={"feature": feature})
    return info


async def usage_summary(session: AsyncSession, company_id: str) -> dict[str, Any]:
    info = await plan_of(session, company_id)
    return {
        "quotes": {"limit": info.limits.get("quotes_month"), "used": await used_this_month(session, company_id, "quotes")},
        "invoices": {
            "limit": info.limits.get("invoices_month"),
            "used": await used_this_month(session, company_id, "invoices"),
        },
        "listings": {"limit": info.limits.get("listings"), "used": await listings_used(session, company_id)},
        "seats": {"limit": info.limits.get("team_seats"), "used": await seats_used(session, company_id)},
        "resets_on": str(next_reset()),
    }  # fmt: skip

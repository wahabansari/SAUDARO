"""Who is calling Module 2 routes: a guest or a signed-in viewer, a store member, or staff."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from saudaro_api import ratelimit
from saudaro_api.auth.jwt import TokenUser
from saudaro_api.deps import DbSession, Member, SignedIn, Svc, client_ip, member_of_company
from saudaro_api.errors import AppError
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.services import Services

Kind = Literal["list", "detail"]
_LIMITS = {
    ("list", False): ratelimit.LIST_GUEST,
    ("list", True): ratelimit.LIST_USER,
    ("detail", False): ratelimit.DETAIL_GUEST,
    ("detail", True): ratelimit.DETAIL_USER,
}


@dataclass(frozen=True)
class Viewer:
    """The reader of a public page. Guests have no user id; everything they may see is decided from this one object."""

    user_id: str | None
    ip: str | None
    company_id: str | None = None
    company_level: int = 0
    store_member: bool = False

    @property
    def is_authenticated(self) -> bool:
        return self.user_id is not None

    @property
    def subject(self) -> str:
        return self.user_id or f"ip:{self.ip or 'unknown'}"

    def can_open(self, access: str) -> bool:
        """Documents: guests open nothing. Signed-in users open `public` ones; `verified_importers` need Level 1+."""
        if not self.is_authenticated:
            return False
        return access == "public" or (access == "verified_importers" and self.company_level >= 1)


async def _throttle(svc: Services, limit: ratelimit.Limit, subject: str) -> None:
    """Counted in its own transaction, so a request that later fails (404, 422) still uses up its try."""
    async with svc.db.sessionmaker() as s, s.begin():
        wait = await ratelimit.hit(s, limit, subject)
    if wait is not None:
        raise ratelimit.rate_limited(wait)


async def _token_user(request: Request) -> TokenUser | None:
    header = request.headers.get("authorization", "")
    if not header:
        return None
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AppError("AUTH_SESSION_ENDED", "Sign in to continue.", 401)
    claims = await run_in_threadpool(request.app.state.verifier.verify, token)
    return TokenUser(id=str(claims["sub"]), email=claims.get("email"), token=token)


def viewer_for(kind: Kind):  # type: ignore[no-untyped-def]
    async def dependency(request: Request, svc: Svc, session: DbSession) -> Viewer:
        user = await _token_user(request)
        ip = client_ip(request)
        if user is None:
            viewer = Viewer(user_id=None, ip=ip)
        else:
            row = (
                await session.execute(
                    select(CompanyMember.company_id, Company.verification_level)
                    .join(Company, Company.id == CompanyMember.company_id)
                    .where(CompanyMember.user_id == user.id, CompanyMember.status == "active")
                )
            ).first()
            viewer = Viewer(
                user_id=user.id,
                ip=ip,
                company_id=row.company_id if row else None,
                company_level=int(row.verification_level) if row else 0,
                store_member=row is not None,
            )
            request.state.user_id = user.id
        await _throttle(svc, _LIMITS[(kind, viewer.is_authenticated)], viewer.subject)
        return viewer

    return dependency


ListViewer = Annotated[Viewer, Depends(viewer_for("list"))]
DetailViewer = Annotated[Viewer, Depends(viewer_for("detail"))]


async def throttle_subject(svc: Services, limit: ratelimit.Limit, subject: str) -> None:
    await _throttle(svc, limit, subject)


# ---- store members ----
def store_role(*allowed: str):  # type: ignore[no-untyped-def]
    """A member of an exporter (or both) company with one of the roles. Importer-only companies have no store."""

    async def check(member: Annotated[Member, Depends(member_of_company)], session: DbSession) -> Member:
        kind = (await session.execute(select(Company.kind).where(Company.id == member.company_id))).scalar_one()
        if kind == "importer":
            raise AppError("FORBIDDEN", "Your company type has no store.", 403)
        if member.role not in allowed:
            raise AppError("FORBIDDEN", "Your role does not allow this action.", 403)
        return member

    return check


StoreAny = Annotated[Member, Depends(store_role("owner", "admin", "sales", "viewer"))]
StoreEditor = Annotated[Member, Depends(store_role("owner", "admin", "sales"))]
StoreAdmin = Annotated[Member, Depends(store_role("owner", "admin"))]
StoreOwner = Annotated[Member, Depends(store_role("owner"))]


# ---- staff ----
@dataclass(frozen=True)
class Staff:
    user_id: str
    email: str | None


async def staff_user(request: Request, user: SignedIn, svc: Svc, session: DbSession) -> Staff:
    """The staff flag is read from the database on every call, and only the internal host may use these routes."""
    settings = svc.settings
    host = request.headers.get("host", "").split(":")[0].lower()
    if settings.staff_host is None:
        if settings.is_production:
            raise AppError("NOT_FOUND", "Not found.", 404)
    elif host != settings.staff_host.lower():
        raise AppError("NOT_FOUND", "Not found.", 404)
    flag = (await session.execute(select(Profile.is_staff).where(Profile.id == user.id))).scalar_one_or_none()
    if not flag:
        raise AppError("FORBIDDEN", "Staff only.", 403)
    return Staff(user.id, user.email)


StaffOnly = Annotated[Staff, Depends(staff_user)]

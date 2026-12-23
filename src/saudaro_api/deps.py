"""Shared request dependencies: who is calling, which company they belong to, and what their role allows."""

import ipaddress
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import ratelimit
from saudaro_api.auth.jwt import TokenUser, current_user
from saudaro_api.db.session import get_db_session
from saudaro_api.errors import AppError
from saudaro_api.models import CompanyMember
from saudaro_api.services import Services, get_services

Role = Literal["owner", "admin", "sales", "viewer"]
# scope="function": the transaction is committed before the response is sent, so a failed save is never reported as success.
DbSession = Annotated[AsyncSession, Depends(get_db_session, scope="function")]
Svc = Annotated[Services, Depends(get_services)]


def client_ip(request: Request) -> str | None:
    """The caller's address if it is a real IP (uvicorn fills it from the proxy header), else None."""
    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None


def request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", ""))


async def signed_in(request: Request, svc: Svc, user: Annotated[TokenUser, Depends(current_user)]) -> TokenUser:
    """The signed-in user, after the per-user request limit (120 a minute). The count commits on its own."""
    async with svc.db.sessionmaker() as session, session.begin():
        wait = await ratelimit.hit(session, ratelimit.REQUESTS_PER_USER, user.id)
    if wait is not None:
        raise ratelimit.rate_limited(wait)
    request.state.user_id = user.id
    return user


@dataclass(frozen=True)
class Member:
    user_id: str
    email: str | None
    company_id: str
    role: Role


async def member_of_company(user: Annotated[TokenUser, Depends(signed_in)], session: DbSession) -> Member:
    """The company always comes from the membership row, never from anything the caller sends."""
    row = (
        await session.execute(
            select(CompanyMember.company_id, CompanyMember.role).where(
                CompanyMember.user_id == user.id, CompanyMember.status == "active"
            )
        )
    ).first()
    if row is None:
        raise AppError("FORBIDDEN", "You do not belong to a company.", 403)
    return Member(user.id, user.email, row.company_id, row.role)


def require_role(*allowed: Role):  # type: ignore[no-untyped-def]
    async def check(member: Annotated[Member, Depends(member_of_company)]) -> Member:
        if member.role not in allowed:
            raise AppError("FORBIDDEN", "Your role does not allow this action.", 403)
        return member

    return check


AnyMember = Annotated[Member, Depends(member_of_company)]
OwnerOrAdmin = Annotated[Member, Depends(require_role("owner", "admin"))]
OwnerOnly = Annotated[Member, Depends(require_role("owner"))]
SignedIn = Annotated[TokenUser, Depends(signed_in)]

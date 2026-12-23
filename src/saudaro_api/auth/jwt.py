"""Access-token check. FastAPI holds no secret that could create a token: it only verifies Supabase's signature."""

from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, Request
from jwt import PyJWKClient

from saudaro_api.config import Settings, get_settings
from saudaro_api.errors import AppError

# Only these algorithms are accepted; "none" and HS256 are never allowed here.
ALLOWED_ALGORITHMS = ["ES256", "RS256"]
AUDIENCE = "authenticated"


@dataclass(frozen=True)
class TokenUser:
    id: str
    email: str | None
    token: str = ""
    aal: str = "aal1"  # assurance level of this session: aal2 once a second factor was checked
    amr: tuple[tuple[str, int], ...] = ()  # (method, unix time) for each way the session was proven
    session_id: str | None = None


class TokenVerifier:
    def __init__(self, settings: Settings, jwks: PyJWKClient | None = None) -> None:
        self._settings = settings
        self._jwks = jwks or PyJWKClient(settings.jwks_url, cache_keys=True, lifespan=3600)

    def verify(self, token: str) -> dict[str, Any]:
        """Blocking (the key fetch may call the network): run it in the thread pool."""
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=AUDIENCE,
                issuer=self._settings.jwt_issuer,
                options={"require": ["exp", "sub", "aud", "iss"]},
                leeway=10,
            )
            return claims
        except jwt.ExpiredSignatureError as exc:
            raise AppError("AUTH_TOKEN_EXPIRED", "Your session expired. Refresh and try again.", 401) from exc
        except jwt.PyJWTError as exc:
            raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401) from exc


def get_verifier(request: Request) -> TokenVerifier:
    verifier: TokenVerifier = request.app.state.verifier
    return verifier


async def current_user(request: Request, verifier: TokenVerifier = Depends(get_verifier)) -> TokenUser:
    """Every signed-in URL depends on this: no valid Bearer token, no data."""
    from starlette.concurrency import run_in_threadpool

    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AppError("AUTH_SESSION_ENDED", "Sign in to continue.", 401)
    claims = await run_in_threadpool(verifier.verify, token)
    amr = tuple(
        (str(item.get("method")), int(item.get("timestamp", 0)))
        for item in claims.get("amr") or []
        if isinstance(item, dict)
    )
    return TokenUser(
        id=str(claims["sub"]),
        email=claims.get("email"),
        token=token,
        aal=str(claims.get("aal") or "aal1"),
        amr=amr,
        session_id=str(claims["session_id"]) if claims.get("session_id") else None,
    )


__all__ = ["TokenUser", "TokenVerifier", "current_user", "get_settings"]

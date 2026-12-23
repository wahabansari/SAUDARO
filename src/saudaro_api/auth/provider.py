"""Supabase Auth over HTTP. Supabase stores passwords and issues tokens; this class only calls its REST API.

`AuthProvider` is the seam the rest of the code uses, so tests can swap in an in-memory version.
"""

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from saudaro_api.config import Settings
from saudaro_api.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class AuthSession:
    access_token: str
    refresh_token: str
    expires_in: int
    user_id: str
    email: str


class InvalidCredentials(Exception):
    pass


class EmailNotConfirmed(Exception):
    pass


class EmailAlreadyExists(Exception):
    pass


class LinkInvalid(Exception):
    pass


class SessionEnded(Exception):
    def __init__(self, *, reused: bool = False) -> None:
        super().__init__("session ended")
        self.reused = reused


class AuthUnavailable(Exception):
    """Supabase answered with something unexpected or could not be reached."""


class AuthProvider(Protocol):
    async def create_user(self, email: str, password: str, *, confirmed: bool) -> str: ...
    async def delete_user(self, user_id: str) -> None: ...
    async def verify_link(self, token_hash: str, *, kind: str) -> AuthSession: ...
    async def login(self, email: str, password: str) -> AuthSession: ...
    async def refresh(self, refresh_token: str) -> AuthSession: ...
    async def logout(self, access_token: str, *, scope: str) -> None: ...
    async def issue_link(self, email: str, kind: str) -> str | None: ...
    async def set_password(self, access_token: str, new_password: str) -> None: ...


def _session(data: dict[str, Any]) -> AuthSession:
    user = data.get("user") or {}
    return AuthSession(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=int(data.get("expires_in", 900)),
        user_id=str(user["id"]),
        email=str(user.get("email", "")).lower(),
    )


# Supabase link types behind our two kinds. Do not use "magiclink" for "email": verifying a magic link for a user
# that is still unconfirmed silently drops their password (checked against the live service), while a "signup"
# link confirms the address and keeps it.
_LINK_TYPES = {"email": "signup", "recovery": "recovery"}


class SupabaseAuth:
    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._base = f"{str(settings.supabase_url).rstrip('/')}/auth/v1"
        self._anon = settings.supabase_anon_key.get_secret_value()
        self._service = settings.supabase_service_key.get_secret_value()

    @staticmethod
    def _key_headers(key: str) -> dict[str, str]:
        # New-style keys (sb_publishable_..., sb_secret_...) are not JWTs and go in `apikey` only; legacy JWT keys
        # also go in the Authorization header.
        return {"apikey": key} if key.startswith("sb_") else {"apikey": key, "Authorization": f"Bearer {key}"}

    def _anon_headers(self) -> dict[str, str]:
        return self._key_headers(self._anon)

    def _service_headers(self) -> dict[str, str]:
        return self._key_headers(self._service)

    async def _call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return await self._client.request(method, f"{self._base}{path}", timeout=10.0, **kwargs)
        except httpx.HTTPError as exc:
            raise AuthUnavailable from exc

    @staticmethod
    def _error_code(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return ""
        return str(body.get("error_code") or body.get("code") or body.get("error") or "")

    async def create_user(self, email: str, password: str, *, confirmed: bool) -> str:
        response = await self._call(
            "POST",
            "/admin/users",
            headers=self._service_headers(),
            json={"email": email, "password": password, "email_confirm": confirmed},
        )
        if response.status_code in (400, 409, 422) and self._error_code(response) in {
            "email_exists",
            "user_already_exists",
        }:
            raise EmailAlreadyExists
        if response.status_code >= 300:
            log.error("supabase_create_user_failed", status=response.status_code)
            raise AuthUnavailable
        return str(response.json()["id"])

    async def delete_user(self, user_id: str) -> None:
        response = await self._call("DELETE", f"/admin/users/{user_id}", headers=self._service_headers())
        if response.status_code >= 300 and response.status_code != 404:
            log.error("supabase_delete_user_failed", status=response.status_code)

    async def issue_link(self, email: str, kind: str) -> str | None:
        """A one-time token for an email link, made with the admin API so Supabase's own mail is never used.

        `kind` is "email" (confirm an address) or "recovery" (reset a password). Returns None when there is no
        such account. The caller should only ask for "email" links for addresses it knows, so that nothing is created
        for a stranger's address.
        """
        response = await self._call(
            "POST",
            "/admin/generate_link",
            headers=self._service_headers(),
            json={"type": _LINK_TYPES[kind], "email": email},
        )
        if response.status_code >= 500:
            raise AuthUnavailable
        if response.status_code >= 300:
            return None
        token = response.json().get("hashed_token")
        return str(token) if token else None

    async def verify_link(self, token_hash: str, *, kind: str) -> AuthSession:
        response = await self._call(
            "POST",
            "/verify",
            headers=self._anon_headers(),
            json={"type": _LINK_TYPES[kind], "token_hash": token_hash},
        )
        if response.status_code in (400, 401, 403, 404, 410, 422):
            raise LinkInvalid
        if response.status_code >= 300:
            raise AuthUnavailable
        return _session(response.json())

    async def login(self, email: str, password: str) -> AuthSession:
        response = await self._call(
            "POST",
            "/token",
            params={"grant_type": "password"},
            headers=self._anon_headers(),
            json={"email": email, "password": password},
        )
        if response.status_code == 400:
            code = self._error_code(response)
            if code == "email_not_confirmed":
                raise EmailNotConfirmed
            raise InvalidCredentials
        if response.status_code in (401, 403, 422):
            raise InvalidCredentials
        if response.status_code >= 300:
            raise AuthUnavailable
        return _session(response.json())

    async def refresh(self, refresh_token: str) -> AuthSession:
        response = await self._call(
            "POST",
            "/token",
            params={"grant_type": "refresh_token"},
            headers=self._anon_headers(),
            json={"refresh_token": refresh_token},
        )
        if response.status_code in (400, 401, 403):
            raise SessionEnded(reused=self._error_code(response) == "refresh_token_already_used")
        if response.status_code >= 300:
            raise AuthUnavailable
        return _session(response.json())

    async def logout(self, access_token: str, *, scope: str) -> None:
        response = await self._call(
            "POST",
            "/logout",
            params={"scope": scope},
            headers={"apikey": self._anon, "Authorization": f"Bearer {access_token}"},
        )
        if response.status_code >= 500:
            raise AuthUnavailable

    async def set_password(self, access_token: str, new_password: str) -> None:
        response = await self._call(
            "PUT",
            "/user",
            headers={"apikey": self._anon, "Authorization": f"Bearer {access_token}"},
            json={"password": new_password},
        )
        if response.status_code >= 300:
            log.error("supabase_set_password_failed", status=response.status_code)
            raise AuthUnavailable

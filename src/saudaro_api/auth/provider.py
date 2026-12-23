"""Supabase Auth over HTTP. Supabase stores passwords and issues tokens; this class only calls its REST API.

`AuthProvider` is the seam the rest of the code uses, so tests can swap in an in-memory version.
"""

import base64
import json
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
    session_id: str | None = None  # the "session_id" claim: one id for every token of the same sign-in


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


class InvalidCode(Exception):
    """The six digit code was wrong or expired."""


@dataclass(frozen=True)
class TotpEnrollment:
    factor_id: str
    secret: str  # shown to the person once, to type into an authenticator app by hand
    uri: str  # the otpauth:// link the QR code carries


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
    async def enroll_totp(self, access_token: str, friendly_name: str) -> TotpEnrollment: ...
    async def verify_totp(self, access_token: str, factor_id: str, code: str) -> AuthSession: ...
    async def delete_factor(self, user_id: str, factor_id: str) -> None: ...


def _session_id(access_token: str) -> str | None:
    """Read from a token Supabase has just handed over over TLS, so it is not trusted for any access decision."""
    try:
        payload = access_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        value = claims.get("session_id")
        return str(value) if value else None
    except (IndexError, ValueError):
        return None


def _session(data: dict[str, Any]) -> AuthSession:
    user = data.get("user") or {}
    return AuthSession(
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=int(data.get("expires_in", 900)),
        user_id=str(user["id"]),
        email=str(user.get("email", "")).lower(),
        session_id=_session_id(str(data["access_token"])),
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

    # ---- two-step verification (Supabase Auth MFA, TOTP) ----
    async def enroll_totp(self, access_token: str, friendly_name: str) -> TotpEnrollment:
        response = await self._call(
            "POST",
            "/factors",
            headers={"apikey": self._anon, "Authorization": f"Bearer {access_token}"},
            json={"factor_type": "totp", "friendly_name": friendly_name, "issuer": "SAUDARO"},
        )
        if response.status_code >= 300:
            log.error("supabase_enroll_failed", status=response.status_code)
            raise AuthUnavailable
        body = response.json()
        totp = body.get("totp") or {}
        return TotpEnrollment(factor_id=str(body["id"]), secret=str(totp["secret"]), uri=str(totp["uri"]))

    async def verify_totp(self, access_token: str, factor_id: str, code: str) -> AuthSession:
        """Challenge and verify in one go. The session that comes back is at assurance level aal2."""
        headers = {"apikey": self._anon, "Authorization": f"Bearer {access_token}"}
        challenge = await self._call("POST", f"/factors/{factor_id}/challenge", headers=headers)
        if challenge.status_code >= 300:
            log.error("supabase_challenge_failed", status=challenge.status_code)
            raise AuthUnavailable
        response = await self._call(
            "POST",
            f"/factors/{factor_id}/verify",
            headers=headers,
            json={"challenge_id": challenge.json()["id"], "code": code},
        )
        if response.status_code in (400, 422):
            raise InvalidCode
        if response.status_code >= 300:
            log.error("supabase_verify_failed", status=response.status_code)
            raise AuthUnavailable
        return _session(response.json())

    async def delete_factor(self, user_id: str, factor_id: str) -> None:
        response = await self._call(
            "DELETE", f"/admin/users/{user_id}/factors/{factor_id}", headers=self._service_headers()
        )
        if response.status_code >= 300 and response.status_code != 404:
            log.error("supabase_delete_factor_failed", status=response.status_code)
            raise AuthUnavailable

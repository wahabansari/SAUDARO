"""In-memory stand-ins for Supabase Auth, the mailer and the breach list, so API tests run without the internet."""

import base64
import itertools
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from saudaro_api import totp
from saudaro_api.auth.provider import (
    AuthSession,
    AuthUnavailable,
    EmailAlreadyExists,
    EmailNotConfirmed,
    InvalidCode,
    InvalidCredentials,
    LinkInvalid,
    SessionEnded,
    TotpEnrollment,
)
from saudaro_api.storage import StorageUnavailable, StoredObject

_counter = itertools.count(1)


@dataclass
class FakeUser:
    id: str
    email: str
    password: str
    confirmed: bool


@dataclass
class FakeFactor:
    id: str
    user_id: str
    secret: str
    verified: bool = False


@dataclass
class FakeAuth:
    users: dict[str, FakeUser] = field(default_factory=dict)  # by email
    sessions: dict[str, str] = field(default_factory=dict)  # refresh token -> user id
    used_refresh: set[str] = field(default_factory=set)
    links: dict[str, tuple[str, str]] = field(default_factory=dict)  # token_hash -> (kind, user id)
    verification_sent: list[str] = field(default_factory=list)
    recovery_sent: list[str] = field(default_factory=list)
    logouts: list[tuple[str, str]] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    down: bool = False
    login_calls: int = 0
    factors: dict[str, FakeFactor] = field(default_factory=dict)  # by factor id
    token_info: dict[str, dict[str, Any]] = field(default_factory=dict)  # access token base -> its claims

    def _issue(self, user: FakeUser, *, session_id: str | None = None, method: str = "password") -> AuthSession:
        n = next(_counter)
        refresh = f"refresh-{n}"
        self.sessions[refresh] = user.id
        access = f"access-{user.id}-{n}"
        now = int(time.time())
        amr = [{"method": "password", "timestamp": now}]
        if method == "totp":
            amr.insert(0, {"method": "totp", "timestamp": now})
        self.token_info[access] = {
            "aal": "aal2" if method == "totp" else "aal1",
            "amr": amr,
            "session_id": session_id or f"sess-{n}",
        }
        return AuthSession(access, refresh, 900, user.id, user.email, self.token_info[access]["session_id"])

    def claims_of(self, access_token: str) -> dict[str, Any]:
        return self.token_info.get(access_token.split(".")[0], {})

    def _by_id(self, user_id: str) -> FakeUser:
        return next(u for u in self.users.values() if u.id == user_id)

    def make_link(self, email: str, kind: str) -> str:
        token = f"hash-{next(_counter):06d}"
        self.links[token] = (kind, self.users[email].id)
        return token

    async def create_user(self, email: str, password: str, *, confirmed: bool) -> str:
        if self.down:
            raise AuthUnavailable
        if email in self.users:
            raise EmailAlreadyExists
        user = FakeUser(str(uuid.uuid4()), email, password, confirmed)
        self.users[email] = user
        return user.id

    async def delete_user(self, user_id: str) -> None:
        self.deleted.append(user_id)
        self.users = {e: u for e, u in self.users.items() if u.id != user_id}

    async def issue_link(self, email: str, kind: str) -> str | None:
        if self.down:
            raise AuthUnavailable
        if kind == "email":
            self.verification_sent.append(email)
        else:
            self.recovery_sent.append(email)
            if email not in self.users:
                return None
        return self.make_link(email, kind)

    async def verify_link(self, token_hash: str, *, kind: str) -> AuthSession:
        if self.down:
            raise AuthUnavailable
        found = self.links.pop(token_hash, None)
        if found is None or found[0] != kind:
            raise LinkInvalid
        user = self._by_id(found[1])
        user.confirmed = True
        return self._issue(user)

    async def login(self, email: str, password: str) -> AuthSession:
        if self.down:
            raise AuthUnavailable
        self.login_calls += 1
        user = self.users.get(email)
        if user is None or user.password != password:
            raise InvalidCredentials
        if not user.confirmed:
            raise EmailNotConfirmed
        return self._issue(user)

    async def refresh(self, refresh_token: str) -> AuthSession:
        if self.down:
            raise AuthUnavailable
        if refresh_token in self.used_refresh:
            self.sessions = {}
            raise SessionEnded(reused=True)
        user_id = self.sessions.pop(refresh_token, None)
        if user_id is None:
            raise SessionEnded
        self.used_refresh.add(refresh_token)
        return self._issue(self._by_id(user_id))

    async def logout(self, access_token: str, *, scope: str) -> None:
        if self.down:
            raise AuthUnavailable
        self.logouts.append((access_token, scope))

    async def set_password(self, access_token: str, new_password: str) -> None:
        if self.down:
            raise AuthUnavailable
        user_id = access_token.split("-")[1:6]
        user = self._by_id("-".join(user_id))
        user.password = new_password

    async def enroll_totp(self, access_token: str, friendly_name: str) -> TotpEnrollment:
        if self.down:
            raise AuthUnavailable
        user_id = "-".join(access_token.split(".")[0].split("-")[1:6])
        secret = base64.b32encode(os.urandom(10)).decode().rstrip("=")
        factor = FakeFactor(str(uuid.uuid4()), user_id, secret)
        self.factors[factor.id] = factor
        return TotpEnrollment(factor.id, secret, f"otpauth://totp/SAUDARO:{user_id}?secret={secret}&issuer=SAUDARO")

    async def verify_totp(self, access_token: str, factor_id: str, code: str) -> AuthSession:
        if self.down:
            raise AuthUnavailable
        user_id = "-".join(access_token.split(".")[0].split("-")[1:6])
        factor = self.factors.get(factor_id)
        if factor is None or factor.user_id != user_id or not totp.verify(factor.secret, code):
            raise InvalidCode
        factor.verified = True
        sid = self.claims_of(access_token).get("session_id")
        return self._issue(self._by_id(user_id), session_id=sid, method="totp")

    async def delete_factor(self, user_id: str, factor_id: str) -> None:
        if self.down:
            raise AuthUnavailable
        self.factors.pop(factor_id, None)

    def code_for(self, factor_id: str) -> str:
        """A currently valid code for the factor, as the person's phone would show it."""
        return totp.code_at(self.factors[factor_id].secret)


@dataclass
class FakeBreaches:
    bad: set[str] = field(default_factory=lambda: {"password1234567", "qwertyuiop123"})

    async def is_breached(self, password: str) -> bool:
        return password in self.bad


class FakeStorage:
    """Files in memory, per bucket. Signed links just name the file, so tests can see what was asked for."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, str], bytes] = {}
        self.down = False

    async def put(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        if self.down:
            raise StorageUnavailable
        self.files[(bucket, path)] = data

    async def get(self, bucket: str, path: str) -> bytes:
        if self.down or (bucket, path) not in self.files:
            raise StorageUnavailable
        return self.files[(bucket, path)]

    async def delete(self, bucket: str, paths: list[str]) -> None:
        for path in paths:
            self.files.pop((bucket, path), None)

    async def signed_url(self, bucket: str, path: str, expires_in: int = 60) -> str:
        if self.down:
            raise StorageUnavailable
        return f"https://storage.example.test/sign/{bucket}/{path}?expires={expires_in}"

    def public_url(self, path: str) -> str:
        return f"https://storage.example.test/public/{path}"

    async def list_objects(self, bucket: str) -> list[StoredObject]:
        return [StoredObject(p, None) for (b, p) in self.files if b == bucket]

    def in_bucket(self, bucket: str) -> list[str]:
        return sorted(p for (b, p) in self.files if b == bucket)

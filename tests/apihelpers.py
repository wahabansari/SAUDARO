"""A small harness for API tests: real app and database, fake Supabase, fake email."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from fastapi.testclient import TestClient

from saudaro_api.auth.jwt import TokenVerifier
from saudaro_api.email import ConsoleMailer
from saudaro_api.errors import AppError
from saudaro_api.main import create_app
from tests.conftest import make_settings
from tests.fakes import FakeAuth, FakeBreaches, FakeStorage

PASSWORD = "correct horse battery"


class FakeVerifier(TokenVerifier):
    """Accepts the fake tokens FakeAuth hands out ("access-<user id>-<n>") instead of checking a real signature."""

    def __init__(self, auth: FakeAuth) -> None:
        self._auth = auth

    def verify(self, token: str) -> dict[str, Any]:
        parts = token.split("-")
        if parts[0] != "access" or len(parts) < 7:
            raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401)
        user_id = "-".join(parts[1:6])
        for user in self._auth.users.values():
            if user.id == user_id:
                return {"sub": user.id, "email": user.email, **self._auth.claims_of(token)}
        raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401)


@dataclass
class Api:
    client: TestClient
    auth: FakeAuth
    mailer: ConsoleMailer
    breaches: FakeBreaches
    storage: FakeStorage

    def signup_body(self, email: str, **over: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "role": "importer",
            "full_name": "Amina Khan",
            "company_name": "Khan Traders",
            "country": "PK",
            "email": email,
            "password": PASSWORD,
            "accepted_terms": True,
        }
        body.update(over)
        return body

    def register(self, email: str, **over: Any) -> dict[str, Any]:
        """Sign up, confirm the email link, and return the session JSON (with access and refresh tokens)."""
        response = self.client.post("/v1/auth/signup", json=self.signup_body(email, **over))
        assert response.status_code == 202, response.text
        token = self.auth.make_link(email, "email")
        verified = self.client.post("/v1/auth/verify-email", json={"token_hash": token})
        assert verified.status_code == 200, verified.text
        return dict(verified.json())

    @staticmethod
    def bearer(session: dict[str, Any]) -> dict[str, str]:
        return {"Authorization": f"Bearer {session['access_token']}"}

    def member(self, owner_session: dict[str, Any], email: str, role: str) -> dict[str, Any]:
        """Invite `email` into the owner's company and accept; returns that person's session.
        The starter plan holds one seat, so the company is first given the business plan (the seat limit has its own tests)."""
        from tests.m2 import sql

        company = self.client.get("/v1/company", headers=self.bearer(owner_session)).json()["id"]
        sql(
            "INSERT INTO app.plan_grants (company_id, plan_code, source, starts_at, ends_at, note) "
            "SELECT $1::uuid, 'business', 'staff', now() - interval '1 day', now() + interval '1 year', 'test' "
            "WHERE NOT EXISTS (SELECT 1 FROM app.plan_grants WHERE company_id = $1::uuid)",
            company,
        )
        sent = self.client.post(
            "/v1/company/invitations", json={"email": email, "role": role}, headers=self.bearer(owner_session)
        )
        assert sent.status_code == 201, sent.text
        link = self.mailer.sent[-1].text.split("token=")[1].split()[0]
        accepted = self.client.post(
            "/v1/invitations/accept",
            json={"token": link, "full_name": "Team Mate", "password": PASSWORD, "accepted_terms": True},
        )
        assert accepted.status_code == 200, accepted.text
        login = self.client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert login.status_code == 200, login.text
        return dict(login.json())


@contextmanager
def build_api(**settings_over: Any) -> Iterator[Api]:
    auth, mailer, breaches, storage = FakeAuth(), ConsoleMailer(), FakeBreaches(), FakeStorage()
    app = create_app(
        make_settings(**settings_over),
        FakeVerifier(auth),
        auth_provider=auth,
        mailer=mailer,
        breaches=breaches,
        storage=storage,
    )
    with TestClient(app, raise_server_exceptions=False, client=("203.0.113.9", 50000)) as client:
        yield Api(client, auth, mailer, breaches, storage)

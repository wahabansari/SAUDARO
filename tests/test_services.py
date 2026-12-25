"""Unit tests for the pieces that talk to the outside: Supabase, the breach list, rates, email and encryption."""

import asyncio
import base64
import json
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import text

from saudaro_api import ratelimit
from saudaro_api.auth.provider import (
    AuthUnavailable,
    EmailAlreadyExists,
    EmailNotConfirmed,
    InvalidCredentials,
    LinkInvalid,
    SessionEnded,
    SupabaseAuth,
)
from saudaro_api.db.session import Database
from saudaro_api.email import ConsoleMailer, Email, MailtrapMailer, build_mailer, invitation_email
from saudaro_api.jobs.fx_refresh import FxError, fetch_rates, refresh
from saudaro_api.security import FieldCrypto, HibpBreachChecker, last4, mask
from tests.conftest import APP_URL, make_settings

pytestmark = pytest.mark.asyncio

SESSION_JSON = {"access_token": "a", "refresh_token": "r", "expires_in": 900, "user": {"id": "u1", "email": "A@X.com"}}


def _auth(handler: Callable[[httpx.Request], httpx.Response]) -> SupabaseAuth:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return SupabaseAuth(client, make_settings())


async def test_supabase_login_success_sends_the_right_request() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), key=request.headers["apikey"], body=json.loads(request.content))
        return httpx.Response(200, json=SESSION_JSON)

    session = await _auth(handler).login("a@x.com", "pw")
    assert seen["url"] == "https://project.example.test/auth/v1/token?grant_type=password"
    assert seen["key"] == "anon-key-test" and seen["body"] == {"email": "a@x.com", "password": "pw"}
    assert (session.user_id, session.email, session.expires_in) == ("u1", "a@x.com", 900)


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (400, {"error_code": "invalid_credentials"}, InvalidCredentials),
        (400, {"error_code": "email_not_confirmed"}, EmailNotConfirmed),
        (422, {}, InvalidCredentials),
        (500, {}, AuthUnavailable),
    ],
)
async def test_supabase_login_errors(status: int, body: dict[str, str], error: type[Exception]) -> None:
    auth = _auth(lambda r: httpx.Response(status, json=body))
    with pytest.raises(error):
        await auth.login("a@x.com", "pw")


async def test_supabase_network_failure_is_unavailable_not_a_crash() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(AuthUnavailable):
        await _auth(boom).login("a@x.com", "pw")


async def test_supabase_create_user_uses_the_service_key_and_detects_duplicates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "service-key-test"
        assert json.loads(request.content)["email_confirm"] is False
        return httpx.Response(200, json={"id": "new-id"})

    assert await _auth(handler).create_user("a@x.com", "pw", confirmed=False) == "new-id"
    with pytest.raises(EmailAlreadyExists):
        await _auth(lambda r: httpx.Response(422, json={"error_code": "email_exists"})).create_user(
            "a@x.com", "p", confirmed=False
        )
    with pytest.raises(AuthUnavailable):
        await _auth(lambda r: httpx.Response(500, json={})).create_user("a@x.com", "p", confirmed=False)


async def test_supabase_verify_refresh_and_other_calls() -> None:
    ok = _auth(lambda r: httpx.Response(200, json=SESSION_JSON))
    assert (await ok.verify_link("hash", kind="email")).access_token == "a"
    assert (await ok.refresh("tok")).refresh_token == "r"
    with pytest.raises(LinkInvalid):
        await _auth(lambda r: httpx.Response(403, json={})).verify_link("hash", kind="email")
    with pytest.raises(SessionEnded) as reused:
        await _auth(lambda r: httpx.Response(400, json={"error_code": "refresh_token_already_used"})).refresh("tok")
    assert reused.value.reused
    with pytest.raises(SessionEnded) as plain:
        await _auth(lambda r: httpx.Response(400, json={"error_code": "refresh_token_not_found"})).refresh("tok")
    assert not plain.value.reused
    calls: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        calls.append(
            f"{request.method} {request.url.path}{'?' + request.url.query.decode() if request.url.query else ''}"
        )
        return httpx.Response(200, json={})

    quiet = _auth(record)
    await quiet.issue_link("a@x.com", "email")
    await quiet.issue_link("a@x.com", "recovery")
    await quiet.logout("jwt", scope="global")
    await quiet.set_password("jwt", "new-pass-phrase")
    await quiet.delete_user("u1")
    assert calls == [
        "POST /auth/v1/admin/generate_link",
        "POST /auth/v1/admin/generate_link",
        "POST /auth/v1/logout?scope=global",
        "PUT /auth/v1/user",
        "DELETE /auth/v1/admin/users/u1",
    ]
    with pytest.raises(AuthUnavailable):
        await _auth(lambda r: httpx.Response(500, json={})).set_password("jwt", "x")


async def test_breach_check_sends_only_a_five_character_prefix() -> None:
    import hashlib

    digest = hashlib.sha1(b"hunter2-hunter2", usedforsecurity=False).hexdigest().upper()
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, text=f"{digest[5:]}:42\nAAAAA:0\n")

    checker = HibpBreachChecker(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)), "https://pw.example.test/range"
    )
    assert await checker.is_breached("hunter2-hunter2") is True
    assert paths == [f"/range/{digest[:5]}"]
    padded = HibpBreachChecker(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="ZZZZ:0\n"))),
        "https://pw.example.test/range",
    )
    assert await padded.is_breached("hunter2-hunter2") is False


async def test_breach_check_fails_open_when_the_service_is_down() -> None:
    checker = HibpBreachChecker(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))), "https://pw.example.test"
    )
    assert await checker.is_breached("anything-anything") is False


async def test_encryption_round_trip_rotation_and_tamper_checks() -> None:
    key1 = base64.b64encode(b"1" * 32).decode()
    key2 = base64.b64encode(b"2" * 32).decode()
    old = FieldCrypto(f"1:{key1}")
    blob = old.encrypt("TAX-123", context="c:tax")
    assert b"TAX-123" not in blob and blob[0] == 1
    rotated = FieldCrypto(f"1:{key1},2:{key2}")
    assert rotated.decrypt(blob, context="c:tax") == "TAX-123"  # old data still reads
    assert rotated.encrypt("x", context="c")[0] == 2  # new data uses the newest key
    assert old.encrypt("TAX-123", context="c:tax") != blob  # a fresh nonce every time
    with pytest.raises(Exception):  # noqa: B017 - any failure is right: a different context must not decrypt
        rotated.decrypt(blob, context="other:tax")
    with pytest.raises(Exception):  # noqa: B017
        rotated.decrypt(blob[:-1] + bytes([blob[-1] ^ 1]), context="c:tax")


@pytest.mark.parametrize(
    "spec", ["", "1:abc", f"1:{base64.b64encode(b'short').decode()}", f"x:{base64.b64encode(b'1' * 32).decode()}"]
)
async def test_bad_encryption_keys_stop_startup(spec: str) -> None:
    with pytest.raises(ValueError):
        FieldCrypto(spec)


async def test_number_helpers() -> None:
    assert last4("REG-1234 5678") == "5678" and last4("ab") == "ab"
    assert mask("5678") == "••••5678" and mask(None) is None and mask("") is None


def _mailtrap_mailer(inbox: str | None, seen: dict[str, object]) -> MailtrapMailer:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), auth=request.headers["authorization"], body=json.loads(request.content))
        return httpx.Response(200, json={"success": True})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return MailtrapMailer(client, "mt_token", "SAUDARO <a@b.com>", inbox)


async def test_mailtrap_sandbox_posts_to_the_inbox_with_the_token() -> None:
    seen: dict[str, object] = {}
    await _mailtrap_mailer("1234", seen).send(Email("to@x.com", "Subject", "text", "<p>html</p>"))
    assert seen["url"] == "https://sandbox.api.mailtrap.io/api/send/1234" and seen["auth"] == "Bearer mt_token"
    body: dict[str, object] = seen["body"]  # type: ignore[assignment]
    assert body["to"] == [{"email": "to@x.com"}] and body["from"] == {"email": "a@b.com", "name": "SAUDARO"}


async def test_mailtrap_without_an_inbox_uses_the_real_sending_api() -> None:
    seen: dict[str, object] = {}
    await _mailtrap_mailer(None, seen).send(Email("to@x.com", "Subject", "text", "<p>html</p>"))
    assert seen["url"] == "https://send.api.mailtrap.io/api/send"


async def test_build_mailer_needs_a_token_for_mailtrap() -> None:
    client = httpx.AsyncClient()
    assert isinstance(build_mailer(make_settings(email_provider="mailtrap"), client), ConsoleMailer)
    assert isinstance(build_mailer(make_settings(email_provider="mailtrap", email_api_key="t"), client), MailtrapMailer)


async def test_invitation_email_escapes_html() -> None:
    mail = invitation_email(
        to="a@x.com", inviter="<script>x</script>", company="A&B", role="sales", link="https://l/?t=1"
    )
    assert "<script>" not in mail.html and "A&amp;B" in mail.html


# ---- exchange rates ----
RATES = {
    "rates": {
        "USD": 1,
        "EUR": 0.9,
        "GBP": 0.8,
        "AED": 3.67,
        "PKR": 280.5,
        "INR": 83.2,
        "CNY": 7.2,
        "JPY": 150.1,
        "XXX": 9,
    }
}


async def test_fx_endpoint_is_public_cached_and_empty_before_the_first_refresh(api) -> None:  # type: ignore[no-untyped-def]
    response = api.client.get("/v1/fx-rates")
    assert response.status_code == 200
    assert response.json() == {"base": "USD", "as_of": None, "rates": {}}
    assert "max-age" in response.headers["cache-control"]


async def test_fx_refresh_stores_exactly_the_eight_currencies(api) -> None:  # type: ignore[no-untyped-def]
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=RATES)))
    db = Database(APP_URL)
    try:
        assert await refresh(db, client, make_settings()) == 8
        assert await refresh(db, client, make_settings()) == 8  # running again updates, never duplicates
    finally:
        await db.close()
    body = api.client.get("/v1/fx-rates").json()
    assert sorted(body["rates"]) == ["AED", "CNY", "EUR", "GBP", "INR", "JPY", "PKR", "USD"]
    assert body["rates"]["PKR"] == 280.5 and body["as_of"]


@pytest.mark.parametrize(
    "payload",
    [
        {"rates": {"USD": 1}},  # missing currencies
        {"rates": {**RATES["rates"], "PKR": 0}},
        {"rates": {**RATES["rates"], "PKR": -3}},
        {"rates": {**RATES["rates"], "PKR": "280"}},
        {"rates": {**RATES["rates"], "PKR": True}},
        {},
    ],
)
async def test_fx_refresh_never_stores_a_partial_or_odd_set(payload: dict[str, object]) -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload)))
    with pytest.raises(FxError):
        await fetch_rates(client, "https://rates.example.test")


async def test_fx_refresh_keeps_old_rates_when_the_provider_fails(api) -> None:  # type: ignore[no-untyped-def]
    good = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=RATES)))
    bad = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    db = Database(APP_URL)
    try:
        await refresh(db, good, make_settings())
        with pytest.raises(httpx.HTTPStatusError):
            await refresh(db, bad, make_settings())
    finally:
        await db.close()
    assert api.client.get("/v1/fx-rates").json()["rates"]["PKR"] == 280.5


# ---- rate limiter against the real database ----
async def test_rate_limiter_counts_locks_clears_and_purges(db: Database) -> None:
    limit = ratelimit.Limit("t", 3, 60)
    async with db.sessionmaker() as s, s.begin():
        assert [await ratelimit.hit(s, limit, "k") for _ in range(3)] == [None, None, None]
        wait = await ratelimit.hit(s, limit, "k")
        assert wait is not None and 0 < wait <= 60
        assert await ratelimit.hit(s, limit, "other") is None  # another subject is separate
        await ratelimit.clear(s, limit, "k")
        assert await ratelimit.hit(s, limit, "k") is None
    locking = ratelimit.Limit("lock", 2, 60, lock_on_reach=True)
    async with db.sessionmaker() as s, s.begin():
        assert await ratelimit.hit(s, locking, "k") is None
        assert await ratelimit.hit(s, locking, "k") is None  # the try that reaches the limit still goes through
        assert await ratelimit.seconds_locked(s, locking, "k") is not None
        assert await ratelimit.hit(s, locking, "k") is not None
        await s.execute(
            text("UPDATE app.rate_limits SET window_start = now() - interval '3 days', locked_until = NULL")
        )
        assert await ratelimit.purge_old(s) >= 1


async def test_two_requests_at_once_cannot_both_win_the_last_slot(db: Database) -> None:
    limit = ratelimit.Limit("race", 5, 60)

    async def one() -> int | None:
        async with db.sessionmaker() as s, s.begin():
            return await ratelimit.hit(s, limit, "same")

    results = await asyncio.gather(*[one() for _ in range(12)])
    assert sum(r is None for r in results) == 5


async def test_email_links_use_the_signup_type_so_the_password_survives() -> None:
    bodies: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"hashed_token": "tok"})

    auth = _auth(handler)
    assert await auth.issue_link("a@x.com", "email") == "tok"
    assert await auth.issue_link("a@x.com", "recovery") == "tok"
    assert [b["type"] for b in bodies] == ["signup", "recovery"]
    assert await _auth(lambda r: httpx.Response(422, json={})).issue_link("a@x.com", "email") is None

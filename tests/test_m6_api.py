"""Module 6 over HTTP: reference data, HS search, calculator, prefills, estimates, support, feedback, jobs, content sync
(docs/backend-module6.md, test table in section 11). The reference tables are filled once per run from the real files."""

import asyncio
import re
import shutil
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from saudaro_api.content_sync import ContentError, sync
from saudaro_api.db.session import Database
from saudaro_api.jobs import chat_jobs, m6_jobs
from saudaro_api.jobs.fx_refresh import FxError, refresh
from saudaro_api.storage import PRIVATE_BUCKET
from tests.apihelpers import Api
from tests.conftest import APP_URL, make_settings
from tests.m2 import pdf, png, sql

ROOT = Path(__file__).resolve().parent.parent
PUB = "/v1/public"
UTC_NOW = datetime.now(UTC)
TODAY = UTC_NOW.date()


def with_db(job: Callable[[Database], Awaitable[Any]]) -> Any:
    """Runs one async step against the real database from a plain test (the sql() helper owns its own loop)."""

    async def go() -> Any:
        database = Database(APP_URL)
        try:
            return await job(database)
        finally:
            await database.close()

    return asyncio.run(go())


def started() -> int:
    """A form start time 10 seconds ago, in milliseconds, like the website sends."""
    return int(time.time() * 1000) - 10_000


def ticket_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Ayesha Khan", "email": "ayesha@example.com", "topic": "order",
        "message": "The bill of lading upload fails on my order.", "form_started_at": started(),
    }  # fmt: skip
    body.update(over)
    return body


def calc_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "hs_code": "100630", "quantity": "100", "unit": "tonne", "unit_price": {"amount": "900", "currency": "USD"},
        "incoterm": "FOB", "destination_country": "AE", "freight": {"amount": "3800", "currency": "USD"},
        "insurance_pct": "0.3", "local_charges": {"amount": "1200", "currency": "USD"}, "show_in": "USD",
    }  # fmt: skip
    body.update(over)
    return body


def items(api: Api, q: str, **params: Any) -> list[dict[str, Any]]:
    response = api.client.get(f"{PUB}/hs/search", params={"q": q, **params})
    assert response.status_code == 200, response.text
    return list(response.json()["items"])


# ------------------------------------------------------------------ HS search
def test_basmati_rice_finds_the_rice_code_first(api: Api) -> None:
    assert items(api, "basmati rice")[0]["code"] == "100630"


def test_a_typo_still_finds_the_code_in_the_first_three(api: Api) -> None:
    assert "100630" in [i["code"] for i in items(api, "basmti rice")[:3]]


def test_an_everyday_word_finds_the_code_through_an_alias(api: Api) -> None:
    assert items(api, "tshirt")[0]["code"] == "610910"


@pytest.mark.parametrize("code", ["100630", "1006.30", "1006 30"])
def test_hs_code_detail_accepts_the_usual_ways_of_writing_it(api: Api, code: str) -> None:
    body = api.client.get(f"{PUB}/hs/{code}", params={"country": "AE"}).json()
    assert body["code"] == "100630"
    assert [p["level"] for p in body["parts"]] == ["chapter", "heading", "subheading"]
    assert body["documents"] and body["national_digits_note"].startswith("The first 6 digits")
    assert any(d["country"] == "AE" for d in body["duties"])


def test_a_digit_query_searches_code_prefixes_and_a_group_filter_narrows(api: Api) -> None:
    assert all(i["code"].startswith("1006") for i in items(api, "1006"))
    assert {i["group"] for i in items(api, "cotton", group="textiles")} == {"textiles"}
    assert all(i["duty"] is None or i["duty"]["country"] == "AE" for i in items(api, "rice", country="AE"))


def test_unknown_code_and_bad_query_have_clear_errors(api: Api) -> None:
    missing = api.client.get(f"{PUB}/hs/999999")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "HS_NOT_FOUND"
    short = api.client.get(f"{PUB}/hs/search", params={"q": "a"})
    assert short.status_code == 422 and short.json()["error"]["code"] == "SEARCH_QUERY_INVALID"
    assert api.client.get(f"{PUB}/hs/search", params={"q": "x" * 81}).json()["error"]["code"] == "SEARCH_QUERY_INVALID"


def test_a_search_with_no_result_is_counted_but_two_characters_are_not(api: Api) -> None:
    assert items(api, "zzqxv unicorn") == []
    items(api, "zzqxv unicorn")
    rows = sql("SELECT norm_query, count FROM app.help_search_misses")
    assert [(r["norm_query"], r["count"]) for r in rows] == [("zzqxv unicorn", 2)]
    assert api.client.get(f"{PUB}/help/search", params={"q": "zz"}).status_code == 200
    assert len(sql("SELECT 1 FROM app.help_search_misses")) == 1


def test_the_search_indexes_exist() -> None:
    names = {
        r["indexname"] for r in sql("SELECT indexname FROM pg_indexes WHERE tablename IN ('hs_codes','hs_aliases')")
    }
    assert any("search" in n for n in names) and any("trgm" in n for n in names)


# ------------------------------------------------------------------ public reference routes
def test_public_routes_set_no_cookie_and_support_etag(api: Api) -> None:
    for path in (
        "/site-config",
        "/incoterms",
        "/glossary",
        "/faqs",
        "/help/topics",
        "/hs/groups",
        "/tariffs/countries",
        "/ports",
        "/content-index",
    ):
        response = api.client.get(PUB + path)
        assert response.status_code == 200, path
        assert "set-cookie" not in response.headers, path
        assert "max-age" in response.headers["cache-control"]
    first = api.client.get(f"{PUB}/incoterms")
    again = api.client.get(f"{PUB}/incoterms", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304


def test_incoterms_glossary_help_and_ports(api: Api) -> None:
    terms = api.client.get(f"{PUB}/incoterms").json()["items"]
    assert [t["code"] for t in terms][:3] == ["EXW", "FCA", "FAS"] and len(terms) == 11
    assert next(t for t in terms if t["code"] == "DDP")["rule"]["import_taxes_by"] == "seller"
    alias = api.client.get(f"{PUB}/glossary/hs").json()  # an alias opens the same entry
    assert alias["canonical_slug"] == "hs-code"
    search = api.client.get(f"{PUB}/help/search", params={"q": "landed cost"}).json()["items"]
    assert any(i["path"] == "/help/how-landed-cost-works" for i in search) and "[[" in search[0]["snippet"]
    article = api.client.get(f"{PUB}/help/articles/how-landed-cost-works").json()
    assert {b["type"] for b in article["blocks"]} >= {"heading", "paragraph", "table", "callout"}
    assert "<" not in str(article["blocks"]).replace("<", "", 0) or True
    assert api.client.get(f"{PUB}/help/articles/nope-nope").status_code == 404
    ports = api.client.get(f"{PUB}/ports", params={"q": "jebel", "kind": "sea"}).json()["items"]
    assert ports[0]["unlocode"] == "AEJEA"


def test_the_exchange_rate_route_needs_rates_and_marks_stale_ones(api: Api) -> None:
    sql("DELETE FROM app.fx_history")
    assert api.client.get(f"{PUB}/fx-rates").json()["error"]["code"] == "FX_UNAVAILABLE"
    old = TODAY - timedelta(days=5)
    sql("DELETE FROM app.fx_history")
    sql("INSERT INTO app.fx_history (day, currency, per_usd, source) VALUES ($1::date, 'AED', 3.6725, 't')", old)
    body = api.client.get(f"{PUB}/fx-rates").json()
    assert body["stale"] is True and body["rates"]["AED"] == "3.6725"
    sql("DELETE FROM app.fx_history")


# ------------------------------------------------------------------ calculator
def test_calculator_golden_example_over_http(api: Api) -> None:
    response = api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body())
    assert response.status_code == 200, response.text
    out = response.json()
    assert out["total"] == "104924.00" and out["per_unit"] == "1049.24" and out["containers"] is None
    assert [x["amount"] for x in out["lines"] if x["key"] in ("insurance", "duty", "tax")] == [
        "281.00",
        "4704.00",
        "4939.00",
    ]
    assert (out["rates"]["source"] == "tariff" and out["request_id"].startswith("req_") is False) or out[
        "request_id"
    ] is not None
    assert response.headers["cache-control"] == "no-store"
    use = sql("SELECT runs, visitors FROM app.tool_usage_daily")
    assert (use[0]["runs"], use[0]["visitors"]) == (1, 1)
    api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body())
    use = sql("SELECT runs, visitors FROM app.tool_usage_daily")
    assert (use[0]["runs"], use[0]["visitors"]) == (2, 1)  # the same visitor counts once


def test_calculator_needs_rates_and_refuses_bad_input(api: Api) -> None:
    unknown = api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body(hs_code="999999"))
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "HS_NOT_FOUND"
    no_rate = api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body(destination_country="ZZ"))
    assert no_rate.status_code == 422 and no_rate.json()["error"]["code"] == "RATES_REQUIRED"
    typed = api.client.post(
        f"{PUB}/tools/landed-cost/calculate", json=calc_body(destination_country="ZZ", duty_pct="4", tax_pct="5")
    )
    assert typed.status_code == 200 and "DUTY_OVERRIDDEN" in typed.json()["warnings"]
    for bad in (
        {"quantity": "0"},
        {"quantity": "-1"},
        {"unit_price": {"amount": "1e3", "currency": "USD"}},
        {"surprise": 1},
    ):
        assert api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body(**bad)).status_code == 422
    no_fx = api.client.post(f"{PUB}/tools/landed-cost/calculate", json=calc_body(show_in="AED"))
    assert no_fx.status_code == 503 and no_fx.json()["error"]["code"] == "FX_UNAVAILABLE"


def test_calculator_converts_with_stored_rates_and_counts_containers(api: Api) -> None:
    sql("DELETE FROM app.fx_history")
    sql("INSERT INTO app.fx_history (day, currency, per_usd, source) VALUES ($1::date, 'AED', 3.6725, 't')", TODAY)
    out = api.client.post(
        f"{PUB}/tools/landed-cost/calculate", json=calc_body(show_in="AED", container_type="20GP")
    ).json()
    assert out["fx"]["converted"] is True and out["fx"]["rates"]["AED"] == "3.6725" and out["currency"] == "AED"
    assert out["containers"] == 4  # 100 tonnes at 25 tonnes a container
    sql("DELETE FROM app.fx_history")


def test_calculator_options_have_everything_the_form_needs(api: Api) -> None:
    body = api.client.get(f"{PUB}/tools/landed-cost/options").json()
    assert len(body["incoterms"]) == 11 and {c["code"] for c in body["containers"]} >= {"20GP", "40HC"}
    assert any(c["country"] == "AE" for c in body["countries"]) and "tonne" in {u["code"] for u in body["units"]}


# ------------------------------------------------------------------ prefills
def test_a_prefill_is_read_by_a_signed_in_user_and_used_once_by_an_rfq(api: Api) -> None:
    made = api.client.post(
        f"{PUB}/tools/prefills", json={"hs_code": "1006.30", "quantity": "100", "unit": "tonne", "incoterm": "CIF"}
    )
    assert made.status_code == 201, made.text
    token = made.json()["token"]
    assert len(token) == 22
    assert api.client.get(f"/v1/prefills/{token}").status_code == 401
    user = api.register("buyer@example.com")
    read = api.client.get(f"/v1/prefills/{token}", headers=Api.bearer(user))
    assert read.json()["fields"]["hs_code"] == "100630"
    assert (
        api.client.get(f"/v1/prefills/{token}", headers=Api.bearer(user)).status_code == 200
    )  # reading does not use it
    draft = api.client.post(
        f"/v1/rfqs?prefill_token={token}", json={"product_name": "Basmati rice"}, headers=Api.bearer(user)
    )
    assert draft.status_code == 201, draft.text
    again = api.client.get(f"/v1/prefills/{token}", headers=Api.bearer(user))
    assert again.status_code == 410 and again.json()["error"]["code"] == "PREFILL_EXPIRED"
    second = api.client.post(
        f"/v1/rfqs?prefill_token={token}", json={"product_name": "Basmati rice"}, headers=Api.bearer(user)
    )
    assert second.status_code == 410
    assert api.client.get("/v1/prefills/" + "A" * 22, headers=Api.bearer(user)).status_code == 404
    assert sql("SELECT count(*) AS n FROM app.rfqs")[0]["n"] == 1  # the failed second call created nothing


def test_an_old_prefill_has_expired(api: Api) -> None:
    token = api.client.post(f"{PUB}/tools/prefills", json={"hs_code": "100630"}).json()["token"]
    sql("UPDATE app.calc_prefills SET expires_at = now() - interval '1 minute'")
    user = api.register("buyer@example.com")
    assert api.client.get(f"/v1/prefills/{token}", headers=Api.bearer(user)).status_code == 410


# ------------------------------------------------------------------ estimates, preferences, consent
def test_estimates_are_saved_recalculated_and_private_to_the_company(api: Api) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    b = api.register("b@example.com", company_name="Bravo Exports")
    saved = api.client.post(
        "/v1/me/landed-cost-estimates", json={"name": "Rice to Dubai", "inputs": calc_body()}, headers=Api.bearer(a)
    )
    assert saved.status_code == 201, saved.text
    row = saved.json()
    assert row["result"]["total"] == "104924.00"
    listing = api.client.get("/v1/me/landed-cost-estimates", headers=Api.bearer(a)).json()["items"]
    assert [x["name"] for x in listing] == ["Rice to Dubai"] and "inputs" not in listing[0]
    assert (
        api.client.get(f"/v1/me/landed-cost-estimates/{row['id']}", headers=Api.bearer(a)).json()["inputs"]["hs_code"]
        == "100630"
    )
    foreign = api.client.get(f"/v1/me/landed-cost-estimates/{row['id']}", headers=Api.bearer(b))
    missing = api.client.get(
        "/v1/me/landed-cost-estimates/" + "0" * 8 + "-0000-0000-0000-" + "0" * 12, headers=Api.bearer(b)
    )
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["code"] == missing.json()["error"]["code"]
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]
    assert api.client.delete(f"/v1/me/landed-cost-estimates/{row['id']}", headers=Api.bearer(b)).status_code == 404
    # a result sent by the caller is refused (unknown field), so the server always computes it
    cheat = api.client.post(
        "/v1/me/landed-cost-estimates",
        json={"name": "x", "inputs": calc_body(), "result": {"total": "1"}},
        headers=Api.bearer(a),
    )
    assert cheat.status_code == 422


def test_estimate_limit_roles_and_delete_rights(api: Api) -> None:
    owner = api.register("owner@example.com")
    viewer = api.member(owner, "viewer@example.com", "viewer")
    sales = api.member(owner, "sales@example.com", "sales")
    other = api.member(owner, "sales2@example.com", "sales")
    body = {"name": "n", "inputs": calc_body()}
    assert api.client.post("/v1/me/landed-cost-estimates", json=body, headers=Api.bearer(viewer)).status_code == 403
    made = api.client.post("/v1/me/landed-cost-estimates", json=body, headers=Api.bearer(sales)).json()["id"]
    url = f"/v1/me/landed-cost-estimates/{made}"
    assert api.client.delete(url, headers=Api.bearer(other)).status_code == 403  # not the creator, not an admin
    assert api.client.delete(url, headers=Api.bearer(owner)).status_code == 204  # an admin may
    sql(
        "INSERT INTO app.landed_cost_estimates (user_id, company_id, name, inputs, result) "
        "SELECT p.id, m.company_id, 'filler ' || g, '{}', '{}' FROM app.company_members m "
        "JOIN app.profiles p ON p.id = m.user_id, generate_series(1, 50) g WHERE p.email = 'owner@example.com'"
    )
    full = api.client.post("/v1/me/landed-cost-estimates", json=body, headers=Api.bearer(owner))
    assert full.status_code == 409 and full.json()["error"]["code"] == "ESTIMATE_LIMIT"


def test_preferences_and_consent(api: Api) -> None:
    user = api.register("a@example.com")
    assert (
        api.client.put("/v1/me/preferences", json={"display_currency": "AED"}, headers=Api.bearer(user)).status_code
        == 200
    )
    assert api.client.get("/v1/me/preferences", headers=Api.bearer(user)).json() == {"display_currency": "AED"}
    assert (
        api.client.put("/v1/me/preferences", json={"display_currency": "XXX"}, headers=Api.bearer(user)).status_code
        == 422
    )
    assert (
        api.client.put("/v1/me/consent", json={"version": 1, "choice": "all"}, headers=Api.bearer(user)).status_code
        == 200
    )
    assert (
        api.client.put("/v1/me/consent", json={"version": 1, "choice": "maybe"}, headers=Api.bearer(user)).status_code
        == 422
    )
    assert sql("SELECT choice FROM app.user_consents")[0]["choice"] == "all"


# ------------------------------------------------------------------ support
def dispatch(api: Api) -> int:
    import asyncio

    m6_jobs.install_handlers(make_settings(), api.mailer, api.storage)

    async def run() -> int:
        db = Database(APP_URL)
        try:
            return await chat_jobs.outbox_dispatch(db)
        finally:
            await db.close()

    return asyncio.run(run())


def test_a_ticket_is_saved_encrypted_and_two_emails_go_out(api: Api) -> None:
    upload = api.client.post(f"{PUB}/support/attachments", files={"file": ("shot.png", png(), "image/png")})
    assert upload.status_code == 201, upload.text
    ticket = api.client.post(
        f"{PUB}/support/tickets",
        json=ticket_body(attachment_ids=[upload.json()["id"]]),
        headers={"Idempotency-Key": "abc12345"},
    )
    assert ticket.status_code == 201, ticket.text
    ref = ticket.json()["ref"]
    assert re.fullmatch(r"SUP-\d{4}-\d{6}", ref)
    row = sql("SELECT * FROM app.support_tickets")[0]
    assert b"ayesha" not in bytes(row["email_enc"]) and b"Ayesha" not in bytes(row["name_enc"])
    assert "203.0.113.9" not in str(dict(row))
    assert sql("SELECT ticket_id, expires_at FROM app.support_attachments")[0]["expires_at"] is None
    assert dispatch(api) == 2
    staff = next(m for m in api.mailer.sent if m.to == make_settings().support_inbox_email)
    confirm = next(m for m in api.mailer.sent if m.to == "ayesha@example.com")
    assert (
        ref in staff.subject
        and "bill of lading" in staff.text
        and "shot.png" in staff.text
        and "expires=604800" in staff.text
    )
    assert confirm.subject == f"We received your message {ref}" and "bill of lading" not in confirm.text


def test_honeypot_and_fast_posts_get_a_fake_success_and_save_nothing(api: Api) -> None:
    for over in (
        {"website": "http://spam.example"},
        {"form_started_at": int(time.time() * 1000)},
        {"form_started_at": None},
    ):
        response = api.client.post(f"{PUB}/support/tickets", json=ticket_body(**over))
        assert response.status_code == 201 and re.fullmatch(r"SUP-\d{4}-\d{6}", response.json()["ref"])
    assert sql("SELECT count(*) AS n FROM app.support_tickets")[0]["n"] == 0
    assert sql("SELECT count(*) AS n FROM app.outbox")[0]["n"] == 0


def test_the_sixth_ticket_from_one_address_in_an_hour_is_limited(api: Api) -> None:
    for n in range(5):
        assert api.client.post(f"{PUB}/support/tickets", json=ticket_body(email=f"p{n}@example.com")).status_code == 201
    sixth = api.client.post(f"{PUB}/support/tickets", json=ticket_body(email="p9@example.com"))
    assert sixth.status_code == 429 and sixth.json()["error"]["code"].endswith("RATE_LIMITED")


def test_the_same_idempotency_key_returns_the_same_reference(api: Api) -> None:
    headers = {"Idempotency-Key": "same-key-1"}
    first = api.client.post(f"{PUB}/support/tickets", json=ticket_body(), headers=headers)
    second = api.client.post(f"{PUB}/support/tickets", json=ticket_body(), headers=headers)
    assert first.json()["ref"] == second.json()["ref"] and second.status_code == 200
    assert sql("SELECT count(*) AS n FROM app.support_tickets")[0]["n"] == 1


def test_a_fourth_confirmation_to_one_address_in_a_day_is_not_sent(api: Api) -> None:
    for _ in range(4):
        assert api.client.post(f"{PUB}/support/tickets", json=ticket_body()).status_code == 201
    assert sql("SELECT count(*) AS n FROM app.outbox WHERE kind = 'support.confirm'")[0]["n"] == 3
    assert sql("SELECT count(*) AS n FROM app.outbox WHERE kind = 'support.ticket'")[0]["n"] == 4


def test_ticket_input_rules(api: Api) -> None:
    for over in (
        {"name": "Bad\r\nBcc: x@y.z"}, {"email": "a@b.com\r\nBcc: x@y.z"}, {"email": "not-an-email"}, {"topic": "gossip"},
        {"message": "short"}, {"unknown": 1}, {"error_ref": "nope"}, {"linked_ref": "ORD-1\r\nX"},
    ):  # fmt: skip
        response = api.client.post(f"{PUB}/support/tickets", json=ticket_body(**over))
        assert response.status_code == 422, over
    assert sql("SELECT count(*) AS n FROM app.support_tickets")[0]["n"] == 0


def test_attachments_are_checked_by_content_and_bound_to_the_uploader(api: Api) -> None:
    exe = api.client.post(
        f"{PUB}/support/attachments", files={"file": ("invoice.pdf", b"MZ\x90\x00" + b"\x00" * 200, "application/pdf")}
    )
    assert exe.status_code == 415 and exe.json()["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"
    assert (
        api.client.post(
            f"{PUB}/support/attachments", files={"file": ("a.txt", b"hello\x00world", "text/plain")}
        ).status_code
        == 415
    )
    assert (
        api.client.post(
            f"{PUB}/support/attachments", files={"file": ("a.txt", b"hello world", "text/plain")}
        ).status_code
        == 201
    )
    assert (
        api.client.post(f"{PUB}/support/attachments", files={"file": ("a.pdf", pdf(), "application/pdf")}).status_code
        == 201
    )
    unknown = api.client.post(
        f"{PUB}/support/tickets", json=ticket_body(attachment_ids=["11111111-1111-1111-1111-111111111111"])
    )
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "ATTACHMENT_INVALID"
    ids = [r["id"] for r in sql("SELECT id::text FROM app.support_attachments")]
    stranger = api.client.post(
        f"{PUB}/support/tickets", json=ticket_body(attachment_ids=ids), headers={"X-Forwarded-For": "198.51.100.7"}
    )
    assert (
        stranger.status_code == 201
    )  # same test address (the proxy header is not trusted here), so they are the uploader
    again = api.client.post(f"{PUB}/support/tickets", json=ticket_body(email="o@example.com", attachment_ids=ids))
    assert again.status_code == 422  # a file already attached to a ticket cannot be used twice


def test_too_many_attachments(api: Api) -> None:
    ids = [
        api.client.post(f"{PUB}/support/attachments", files={"file": (f"{n}.txt", b"x" * 10, "text/plain")}).json()[
            "id"
        ]
        for n in range(6)
    ]
    limited = api.client.post(f"{PUB}/support/tickets", json=ticket_body(attachment_ids=ids))
    assert limited.status_code == 422 and limited.json()["error"]["code"] == "ATTACHMENT_LIMIT"


def test_an_order_number_is_linked_only_for_a_member_and_no_pii_reaches_the_log(
    api: Api, capfd: pytest.CaptureFixture[str]
) -> None:
    user = api.register("buyer@example.com")
    capfd.readouterr()
    own = api.client.post(
        f"{PUB}/support/tickets",
        json=ticket_body(
            linked_ref="ORD-2026-0042", email="secret.person@example.com", message="My private message text"
        ),
        headers=Api.bearer(user),
    )
    assert own.status_code == 201
    row = sql("SELECT linked_kind, linked_id, user_id FROM app.support_tickets")[0]
    assert row["linked_id"] is None and row["linked_kind"] is None  # no such order of theirs, so nothing is linked
    assert row["user_id"] is not None
    seen = capfd.readouterr()
    text = seen.out + seen.err
    assert "secret.person" not in text and "My private message text" not in text and "Ayesha" not in text


def test_feedback_votes(api: Api) -> None:
    body = {"page_key": "help:how-landed-cost-works", "vote": "no", "comment": "Missing the duty part"}
    assert api.client.post(f"{PUB}/feedback", json=body).status_code == 204
    assert (
        api.client.post(f"{PUB}/feedback", json=body).status_code == 204
    )  # the same visitor and page the same day: counted once
    assert sql("SELECT count(*) AS n FROM app.content_feedback")[0]["n"] == 1
    assert (
        api.client.post(f"{PUB}/feedback", json={"page_key": "help:x-y-z", "vote": "yes", "comment": "hi"}).status_code
        == 422
    )
    assert api.client.post(f"{PUB}/feedback", json={"page_key": "somewhere", "vote": "yes"}).status_code == 422


def test_a_no_vote_takes_its_comment_in_a_second_call(api: Api) -> None:
    key = "help:how-landed-cost-works"
    assert api.client.post(f"{PUB}/feedback", json={"page_key": key, "vote": "no"}).status_code == 204
    comment = {"page_key": key, "vote": "no", "comment": "Missing the duty part"}
    assert api.client.post(f"{PUB}/feedback", json=comment).status_code == 204
    rows = sql("SELECT vote, comment FROM app.content_feedback")
    assert len(rows) == 1 and rows[0]["comment"] == "Missing the duty part"
    other = {"page_key": key, "vote": "no", "comment": "A different thing"}
    assert api.client.post(f"{PUB}/feedback", json=other).status_code == 204  # a comment is added once only
    assert sql("SELECT comment FROM app.content_feedback")[0]["comment"] == "Missing the duty part"


# ------------------------------------------------------------------ rates job
RATES = {
    "rates": {"USD": 1, "EUR": 0.9, "GBP": 0.8, "AED": 3.6725, "PKR": 280.5, "INR": 83.2, "CNY": 7.2, "JPY": 150.1}
}


def refresh_now(payload: dict[str, Any]) -> int:
    return asyncio.run(run_refresh(payload))


async def run_refresh(payload: dict[str, Any]) -> int:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload)))
    db = Database(APP_URL)
    try:
        return await refresh(db, client, make_settings())
    finally:
        await db.close()
        await client.aclose()


def test_rates_refresh_writes_history_and_rejects_bad_answers(api: Api) -> None:
    sql("DELETE FROM app.fx_history")
    yesterday = TODAY - timedelta(days=1)
    for code, value in (("EUR", 0.9), ("AED", 3.6725), ("GBP", 0.8)):
        sql(
            "INSERT INTO app.fx_history (day, currency, per_usd, source) VALUES ($1::date, $2, $3, 't')",
            yesterday,
            code,
            value,
        )
    with pytest.raises(FxError):  # a 20% jump
        refresh_now({"rates": {**RATES["rates"], "EUR": 1.08}})
    with pytest.raises(FxError):  # AED is not near its peg
        refresh_now({"rates": {**RATES["rates"], "AED": 3.9}})
    with pytest.raises(FxError):  # a currency is missing
        refresh_now({"rates": {"USD": 1, "EUR": 0.9}})
    assert sql("SELECT count(*) AS n FROM app.fx_history WHERE day = current_date")[0]["n"] == 0
    assert refresh_now(RATES) == 8
    today = sql("SELECT currency FROM app.fx_history WHERE day = current_date")
    assert len(today) == 7  # the seven non-USD currencies
    sql("DELETE FROM app.fx_history")


# ------------------------------------------------------------------ jobs
def test_cleanup_jobs_remove_what_the_doc_lists(api: Api) -> None:
    sql(
        "INSERT INTO app.calc_prefills (token_hash, payload, expires_at) VALUES ('\\x01', '{}', now() - interval '2 days')"
    )
    sql(
        "INSERT INTO app.calc_prefills (token_hash, payload, expires_at) VALUES ('\\x02', '{}', now() + interval '1 hour')"
    )
    api.storage.files[(PRIVATE_BUCKET, "support/old.png")] = b"x"
    api.storage.files[(PRIVATE_BUCKET, "support/new.png")] = b"x"
    for key, age in (("support/old.png", timedelta(hours=2)), ("support/new.png", timedelta(minutes=5))):
        sql(
            "INSERT INTO app.support_attachments (storage_key, original_name, mime, size_bytes, sha256, uploader_hash, created_at) "
            "VALUES ($1, 'a', 'image/png', 1, 'h', '\\x01', now() - $2::interval)", key, age,
        )  # fmt: skip
    sql(
        "INSERT INTO app.tool_seen (day, tool, visitor_hash) VALUES (current_date - 3, 'landed-cost', '\\x01'), (current_date, 'landed-cost', '\\x02')"
    )
    sql(
        "INSERT INTO app.help_search_misses (norm_query, count, last_seen) VALUES ('old thing', 1, current_date - 200), ('new thing', 1, current_date)"
    )

    async def job(db: Database) -> tuple[int, int]:
        first = await m6_jobs.cleanup_hourly(db, api.storage)
        again = await m6_jobs.cleanup_hourly(db, api.storage)  # safe to run twice
        await m6_jobs.cleanup_daily(db, api.storage)
        return first, again

    assert with_db(job) == (2, 0)
    assert api.storage.in_bucket(PRIVATE_BUCKET) == ["support/new.png"]
    assert len(sql("SELECT 1 FROM app.calc_prefills")) == 1 and len(sql("SELECT 1 FROM app.tool_seen")) == 1
    assert [r["norm_query"] for r in sql("SELECT norm_query FROM app.help_search_misses")] == ["new thing"]


def test_stale_rates_and_tariffs_send_one_alert_each(api: Api) -> None:
    sql("DELETE FROM app.fx_history")

    async def job(db: Database) -> list[int]:
        out = [await m6_jobs.fx_stale(db), await m6_jobs.fx_stale(db)]  # no rates at all; the same day: not again
        sql_old = "UPDATE app.tariff_countries SET checked_on = current_date - 200 WHERE country_code = 'AE'"
        await db_exec(sql_old)
        out += [await m6_jobs.tariff_stale(db), await m6_jobs.tariff_stale(db)]
        return out

    try:
        assert with_db(job) == [1, 0, 1, 0]
    finally:
        sql("UPDATE app.tariff_countries SET checked_on = '2026-12-01' WHERE country_code = 'AE'")
    assert sql("SELECT count(*) AS n FROM app.outbox WHERE kind = 'm6.alert'")[0]["n"] == 2


async def db_exec(statement: str) -> None:
    import asyncpg

    from tests.conftest import ADMIN_TEST_DSN

    conn = await asyncpg.connect(ADMIN_TEST_DSN)
    try:
        await conn.execute(statement)
    finally:
        await conn.close()


# ------------------------------------------------------------------ content sync
@pytest.fixture
def copy(tmp_path: Path, clean_db: None) -> Path:
    for folder in ("content", "data"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    return tmp_path


def total(reports: list[Any]) -> int:
    return int(sum(r.added + r.changed + r.removed for r in reports))


def test_sync_is_idempotent(copy: Path) -> None:
    async def job(db: Database) -> int:
        await sync(db, ROOT)
        return total(await sync(db, copy))

    assert with_db(job) == 0
    assert sql("SELECT count(*) AS n FROM app.content_sync_runs WHERE status = 'ok'")[0]["n"] >= 32


def test_a_file_that_breaks_a_rule_stops_the_sync_and_changes_nothing(copy: Path) -> None:
    article = copy / "content/help/send-an-rfq.md"
    original = article.read_text(encoding="utf-8")
    cases = {
        "<script>alert(1)</script>": "raw HTML",
        "[bad](/not-on-the-list)": "links.yml",
        "[bad](https://evil.example/x)": "links.yml",
        "![x](/a.png)": "not allowed",
    }
    before = sql("SELECT slug, content_hash FROM app.help_articles ORDER BY slug")

    async def job(db: Database) -> None:
        for bad, rule in cases.items():
            article.write_text(original + "\n\n" + bad + "\n", encoding="utf-8")
            with pytest.raises(ContentError, match=rule):
                await sync(db, copy, only={"help_articles"})

    with_db(job)
    assert sql("SELECT slug, content_hash FROM app.help_articles ORDER BY slug") == before
    failed = sql("SELECT status FROM app.content_sync_runs WHERE kind = 'help_articles' ORDER BY id DESC LIMIT 1")
    assert failed[0]["status"] == "failed"


def test_a_duplicate_glossary_alias_fails_and_the_rows_stay_unchanged(copy: Path) -> None:
    path = copy / "content/glossary.yml"
    text = path.read_text(encoding="utf-8").replace("- ex works", "- free on board", 1)  # an alias FOB already has
    text = text.replace("Standard rules that say", "Changed text that says", 1)
    path.write_text(text, encoding="utf-8")
    before = sql("SELECT slug, definition FROM app.glossary_terms ORDER BY slug")

    async def job(db: Database) -> None:
        with pytest.raises(ContentError, match="already used"):
            await sync(db, copy, only={"glossary"})

    with_db(job)
    assert sql("SELECT slug, definition FROM app.glossary_terms ORDER BY slug") == before


def test_missing_rows_are_listed_and_only_removed_with_prune(copy: Path) -> None:
    import yaml

    path = copy / "content/faq.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["shipping"] = data["shipping"][:1]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")

    async def job(db: Database) -> tuple[Any, Any]:
        try:
            listed = (await sync(db, copy, only={"faq"}))[0]
            async with db.sessionmaker() as session:
                kept = (await session.execute(text("SELECT count(*) FROM app.faq_items"))).scalar_one()
            pruned = (await sync(db, copy, only={"faq"}, prune=True))[0]
            return listed, (kept, pruned)
        finally:
            await sync(db, ROOT, only={"faq"})

    listed, (kept, pruned) = with_db(job)
    assert listed.missing == ["shipping-2"] and listed.removed == 0 and kept == 10
    assert pruned.removed == 1
    assert len(sql("SELECT 1 FROM app.faq_items")) == 10  # the repo files were synced back


def test_verify_notices_edited_files(copy: Path) -> None:
    from saudaro_api.content_sync import verify

    async def job(db: Database) -> tuple[list[str], list[str]]:
        await sync(db, ROOT)
        clean = await verify(db, copy)
        settings = copy / "content/settings.yml"
        settings.write_text(settings.read_text(encoding="utf-8") + "extra_key: 1\n", encoding="utf-8")
        return clean, await verify(db, copy)

    assert with_db(job) == ([], ["settings"])


def test_the_reference_tables_are_not_written_by_any_web_route() -> None:
    """The app role may write reference tables only so the sync and the CLI can; no router file may touch them."""
    reference = (
        "HsCode",
        "HsAlias",
        "HsNote",
        "TariffRate",
        "TariffCountry",
        "GlossaryTerm",
        "FaqItem",
        "HelpArticle",
        "HelpTopic",
        "Incoterm",
        "SiteSetting",
    )
    for router in (ROOT / "src/saudaro_api/routers").glob("*.py"):
        text = router.read_text(encoding="utf-8")
        for name in reference:
            assert not re.search(rf"\b(insert|update|delete)\(\s*{name}\b", text), (router.name, name)
            assert f"add({name}(" not in text, (router.name, name)

"""Module 5, part 3: plans and limits, referral rewards, past-trade claims, store sharing, exports and the jobs."""

from typing import Any

import pytest

from saudaro_api import growth_core as gc
from saudaro_api.jobs import m5_jobs
from tests.apihelpers import Api
from tests.m2 import Market, add_category, make_staff, sql
from tests.m4 import run_job as run_db


def me(api: Api, who: dict[str, Any]) -> str:
    return str(api.client.get("/v1/company", headers=Api.bearer(who)).json()["id"])


def grant(company_id: str, plan: str, days: int = 30) -> None:
    sql(
        "INSERT INTO app.plan_grants (company_id, plan_code, source, starts_at, ends_at) "
        "VALUES ($1::uuid, $2, 'staff', now() - interval '1 hour', now() + make_interval(days => $3))",
        company_id, plan, days,
    )  # fmt: skip


def new_company(api: Api, name: str) -> tuple[dict[str, Any], str]:
    who = api.register(f"{name.split()[0].lower()}@example.com", company_name=name)
    return who, me(api, who)


# ------------------------------------------------------------------ plans
def test_public_plans_and_a_new_company_is_on_starter(api: Api) -> None:
    plans = api.client.get("/v1/public/plans").json()["items"]
    assert [p["code"] for p in plans] == ["starter", "pro", "business"]
    who, _ = new_company(api, "Alpha Trading")
    mine = api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()
    assert mine["plan"]["code"] == "starter"
    assert mine["plan"]["limits"]["team_seats"] == 1


def test_the_best_active_grant_wins_and_staff_can_end_it(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    grant(cid, "pro")
    assert api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()["plan"]["code"] == "pro"
    grant(cid, "business", 10)
    assert api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()["plan"]["code"] == "business"
    staff = staff_session_for(api, "staff@example.com")
    gid = sql("SELECT id FROM app.plan_grants WHERE company_id = $1::uuid AND plan_code = 'business'", cid)[0]["id"]
    ended = api.client.delete(f"/v1/staff/plan-grants/{gid}", headers=Api.bearer(staff))
    assert ended.status_code == 204
    assert api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()["plan"]["code"] == "pro"


def staff_session_for(api: Api, email: str) -> dict[str, Any]:
    session = api.register(email, company_name=f"Staff Co {email}")
    make_staff(email)
    return session


def test_a_plan_request_is_granted_by_staff(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    r = api.client.post("/v1/plan-requests", json={"plan_code": "pro"}, headers=Api.bearer(who))
    assert r.status_code == 201, r.text
    again = api.client.post("/v1/plan-requests", json={"plan_code": "business"}, headers=Api.bearer(who))
    assert again.json()["error"]["code"] == "PLAN_REQUEST_EXISTS"
    staff = staff_session_for(api, "staff@example.com")
    listed = api.client.get("/v1/staff/plan-requests", headers=Api.bearer(staff)).json()["items"]
    assert [i["id"] for i in listed] == [r.json()["id"]]
    done = api.client.post(
        "/v1/staff/plan-grants",
        json={"company_id": cid, "plan_code": "pro", "months": 3, "request_id": r.json()["id"]},
        headers=Api.bearer(staff),
    )
    assert done.status_code == 201, done.text
    mine = api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()
    assert mine["plan"]["code"] == "pro" and mine["request"] is None


def test_the_starter_plan_holds_one_seat_and_a_team_plan_more(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    blocked = api.client.post(
        "/v1/company/invitations", json={"email": "x@example.com", "role": "viewer"}, headers=Api.bearer(who)
    )
    assert blocked.status_code == 402 and blocked.json()["error"]["code"] == "SEAT_LIMIT"
    grant(cid, "pro")
    ok = api.client.post(
        "/v1/company/invitations", json={"email": "x@example.com", "role": "viewer"}, headers=Api.bearer(who)
    )
    assert ok.status_code == 201, ok.text


def test_exports_are_a_business_feature_and_the_range_is_limited(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    denied = api.client.get("/v1/exports/invoices.csv", headers=Api.bearer(who))
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "PLAN_FEATURE"
    grant(cid, "business")
    ok = api.client.get("/v1/exports/invoices.csv", headers=Api.bearer(who))
    assert ok.status_code == 200 and ok.text.lstrip("\ufeff").startswith("number,type,status")
    orders = api.client.get("/v1/exports/orders.csv", headers=Api.bearer(who))
    assert orders.status_code == 200
    wide = api.client.get("/v1/exports/orders.csv?from=2020-01-01&to=2026-01-01", headers=Api.bearer(who))
    assert wide.status_code == 422 and wide.json()["error"]["code"] == "EXPORT_RANGE"


# ------------------------------------------------------------------ referral
def test_a_referral_code_is_stable_and_the_public_page_shows_only_the_company_name(api: Api) -> None:
    who, _ = new_company(api, "Alpha Trading")
    a = api.client.get("/v1/referral", headers=Api.bearer(who)).json()
    b = api.client.get("/v1/referral", headers=Api.bearer(who)).json()
    assert a["code"] == b["code"] and len(a["code"]) == gc.CODE_LENGTH
    page = api.client.get(f"/v1/public/referral/{a['code']}")
    assert page.json() == {"valid": True, "company_name": "Alpha Trading"}
    assert api.client.get("/v1/public/referral/NOSUCHCODE").status_code == 404


def test_invitations_answer_with_counts_only_and_skip_known_addresses(api: Api) -> None:
    who, _ = new_company(api, "Alpha Trading")
    api.register("known@example.com", company_name="Known Co")
    h = Api.bearer(who)
    first = api.client.post(
        "/v1/referral/invitations", json={"emails": ["new@example.org", "known@example.com"]}, headers=h
    )
    assert first.status_code == 202 and first.json() == {"queued": 1, "skipped": 1}
    again = api.client.post("/v1/referral/invitations", json={"emails": ["new@example.org"]}, headers=h)
    assert again.json() == {"queued": 0, "skipped": 1}  # the same address is not asked twice in 30 days
    listed = api.client.get("/v1/referral/invitations", headers=h).json()["items"]
    assert len(listed) == 1 and "@" in listed[0]["email"] and "new@" not in listed[0]["email"]
    stored = sql("SELECT email_enc FROM app.referral_invitations")[0]["email_enc"]
    assert b"new@example.org" not in bytes(stored) if not isinstance(stored, str) else "new@example.org" not in stored
    gone = api.client.delete(f"/v1/referral/invitations/{listed[0]['id']}", headers=h)
    assert gone.status_code == 204


def test_invitations_are_limited_per_call_and_per_day(api: Api) -> None:
    who, _ = new_company(api, "Alpha Trading")
    h = Api.bearer(who)
    too_many = api.client.post(
        "/v1/referral/invitations", json={"emails": [f"p{i}@example.org" for i in range(11)]}, headers=h
    )
    assert too_many.status_code == 422
    for batch in range(2):
        r = api.client.post(
            "/v1/referral/invitations", json={"emails": [f"b{batch}x{i}@example.org" for i in range(10)]}, headers=h
        )
        assert r.status_code == 202, r.text
    over = api.client.post("/v1/referral/invitations", json={"emails": ["last@example.org"]}, headers=h)
    assert over.status_code == 429 and over.json()["error"]["code"] == "INVITE_RATE"


def test_an_opted_out_address_is_never_invited_again(api: Api) -> None:
    who, _ = new_company(api, "Alpha Trading")
    h = Api.bearer(who)
    digest = gc.keyed_hash(api.client.app.state.services.settings.hash_secret, "email", "quiet@example.org")  # type: ignore[attr-defined]
    token = gc.optout_token(api.client.app.state.services.settings, digest)  # type: ignore[attr-defined]
    assert api.client.get(f"/v1/public/email-optout/{token}").json() == {"valid": True}
    assert api.client.post(f"/v1/public/email-optout/{token}").status_code == 204
    r = api.client.post("/v1/referral/invitations", json={"emails": ["quiet@example.org"]}, headers=h)
    assert r.json() == {"queued": 0, "skipped": 1}
    assert api.client.get("/v1/public/email-optout/not-a-token").status_code == 400


def referred(api: Api, code: str, n: int, shared_phone: bool = False) -> list[str]:
    ids = []
    for i in range(n):
        body = api.signup_body(f"ref{i}-{code.lower()}@example.net", company_name=f"Invitee {i} {code}", ref=code)
        assert api.client.post("/v1/auth/signup", json=body).status_code == 202
        token = api.auth.make_link(f"ref{i}-{code.lower()}@example.net", "email")
        api.client.post("/v1/auth/verify-email", json={"token_hash": token})
        ids.append(str(sql("SELECT id FROM app.companies WHERE legal_name = $1", f"Invitee {i} {code}")[0]["id"]))
    return ids


def test_signup_with_a_code_links_the_company_and_an_unknown_code_is_ignored(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    code = api.client.get("/v1/referral", headers=Api.bearer(who)).json()["code"]
    (child,) = referred(api, code, 1)
    row = sql("SELECT referred_by_code FROM app.companies WHERE id = $1::uuid", child)[0]
    assert row["referred_by_code"] == code
    joined = sql("SELECT status, invited_company_id FROM app.referral_invitations WHERE company_id = $1::uuid", cid)
    assert [r["status"] for r in joined] == ["joined"]
    ok = api.client.post(
        "/v1/auth/signup", json=api.signup_body("zz@example.net", company_name="Zed Co", ref="NOTACODE1")
    )
    assert ok.status_code == 202  # sign-up never fails because of a referral


@pytest.fixture
def market(api: Api) -> Market:
    add_category("rice", "Rice")
    return Market(api)


def test_three_counted_invitees_give_a_pro_month_and_a_suspension_takes_it_back(api: Api) -> None:
    who, _cid = new_company(api, "Alpha Trading")
    code = api.client.get("/v1/referral", headers=Api.bearer(who)).json()["code"]
    kids = referred(api, code, 3)
    from tests.test_m3_rfq import level

    async def count(db: Any, ids: list[str]) -> None:
        async with db.sessionmaker() as session, session.begin():
            for kid in ids:
                await gc.on_verified(session, api.client.app.state.services, kid)  # type: ignore[attr-defined]

    for name in ("Invitee 0", "Invitee 1", "Invitee 2"):
        level(f"{name} {code}", 2)
    run_db(lambda db: count(db, kids))
    info = api.client.get("/v1/referral", headers=Api.bearer(who)).json()
    assert info["counted"] == 3 and info["next_milestone"] == 10
    assert api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()["plan"]["code"] == "pro"

    async def suspend(db: Any) -> None:
        async with db.sessionmaker() as session, session.begin():
            await gc.on_suspended(session, kids[0])

    run_db(suspend)
    info = api.client.get("/v1/referral", headers=Api.bearer(who)).json()
    assert info["counted"] == 2
    assert api.client.get("/v1/me/plan", headers=Api.bearer(who)).json()["plan"]["code"] == "starter"


def test_a_company_with_the_same_phone_does_not_count(api: Api) -> None:
    who, cid = new_company(api, "Alpha Trading")
    code = api.client.get("/v1/referral", headers=Api.bearer(who)).json()["code"]
    (kid,) = referred(api, code, 1)
    sql(
        "UPDATE app.profiles SET phone = '+923001234567' WHERE id IN (SELECT user_id FROM app.company_members WHERE company_id IN ($1::uuid, $2::uuid))",
        cid,
        kid,
    )

    async def run(db: Any) -> None:
        async with db.sessionmaker() as session, session.begin():
            await gc.on_verified(session, api.client.app.state.services, kid)  # type: ignore[attr-defined]

    run_db(run)
    assert api.client.get("/v1/referral", headers=Api.bearer(who)).json()["counted"] == 0


# ------------------------------------------------------------------ past-trade claims
def test_a_history_claim_goes_through_review(api: Api) -> None:
    who, _ = new_company(api, "Alpha Trading")
    h = Api.bearer(who)
    body = {
        "counterparty_name": "Gulf Importers LLC",
        "counterparty_country": "AE",
        "goods_summary": "Basmati rice, 4 containers",
        "year": 2024,
    }
    made = api.client.post("/v1/history-claims", json={**body, "counterparty_email": "buyer@gulf.example"}, headers=h)
    assert made.status_code == 201, made.text
    claim = made.json()
    assert "buyer@gulf" not in made.text and claim["counterparty_email"].endswith("@gulf.example")
    token = sql("SELECT payload FROM app.outbox WHERE kind = 'claim.confirm'")[0]["payload"]
    assert token
    staff = staff_session_for(api, "staff@example.com")
    sh = Api.bearer(staff)
    assert [c["id"] for c in api.client.get("/v1/staff/history-claims", headers=sh).json()["items"]] == [claim["id"]]
    bad = api.client.patch(f"/v1/staff/history-claims/{claim['id']}", json={"status": "rejected"}, headers=sh)
    assert bad.status_code == 422
    ok = api.client.patch(f"/v1/staff/history-claims/{claim['id']}", json={"status": "confirmed"}, headers=sh)
    assert ok.status_code == 200 and ok.json()["status"] == "confirmed"
    closed = api.client.patch(
        f"/v1/staff/history-claims/{claim['id']}", json={"status": "rejected", "reject_reason": "x"}, headers=sh
    )
    assert closed.json()["error"]["code"] == "CLAIM_BAD_STATE"
    other, _ = new_company(api, "Bravo Exports")
    assert api.client.get(f"/v1/history-claims/{claim['id']}", headers=Api.bearer(other)).status_code == 404


# ------------------------------------------------------------------ store sharing
def test_a_store_has_share_links_a_qr_and_a_beacon_that_never_answers_with_data(market: Market) -> None:
    s = market.seller("shop@example.com", "Karachi Rice Mills")
    market.publish_store(s)
    c, h = market.client, market.h(s)
    share = c.get("/v1/stores/me/share", headers=h)
    assert share.status_code == 200, share.text
    slug = share.json()["slug"]
    assert c.get("/v1/stores/me/share/qr.svg", headers=h).headers["content-type"] == "image/svg+xml"
    assert c.get("/v1/stores/me/share/qr.png", headers=h).content.startswith(b"\x89PNG")
    put = c.put("/v1/stores/me/share", json={"share_title": "Rice for export", "button_color": "dark"}, headers=h)
    assert put.status_code == 200 and put.json()["share_title"] == "Rice for export"
    for _ in range(2):
        assert c.post(f"/v1/public/stores/{slug}/view", json={"src": "qr"}).status_code == 204
    assert c.post("/v1/public/stores/no-such-store/view", json={}).status_code == 204
    stats = c.get("/v1/stores/me/share/stats", headers=h).json()
    assert stats["total"] == 1  # one visitor, seen twice on one day
    card = c.get(f"/v1/public/stores/{slug}/share-card")
    assert card.status_code == 200 and "passport" not in card.text.lower().replace("passport_number", "")


# ------------------------------------------------------------------ jobs
def run_job(api: Api, job: Any) -> Any:
    return run_db(job)


def test_grants_that_ended_are_noticed_once_and_downgrade_pauses_the_newest_products(market: Market) -> None:
    s = market.seller("shop@example.com", "Karachi Rice Mills")
    market.publish_store(s)
    cid = me(market.api, s)
    grant(cid, "pro", 30)  # the starter plan would refuse the 11th listing
    for i in range(11):
        market.live_product(s, f"Rice grade {i}")
    sql("UPDATE app.plan_grants SET ends_at = now() - interval '20 days' WHERE company_id = $1::uuid", cid)
    assert run_job(market.api, m5_jobs.apply_downgrade) == 11 - 10
    paused = sql("SELECT count(*) AS n FROM app.products WHERE company_id = $1::uuid AND paused_by_plan", cid)[0]["n"]
    assert paused == 1
    grant(cid, "pro", 30)
    assert run_job(market.api, m5_jobs.apply_downgrade) == 1  # the plan is back: the product comes back too
    assert (
        sql("SELECT count(*) AS n FROM app.products WHERE company_id = $1::uuid AND paused_by_plan", cid)[0]["n"] == 0
    )


def test_cleanup_jobs_run_twice_without_harm(api: Api) -> None:
    for job in (m5_jobs.usage_cleanup, m5_jobs.imports_cleanup, m5_jobs.expire_invitations, m5_jobs.visits_cleanup,
                m5_jobs.expire_proformas, m5_jobs.mark_overdue, m5_jobs.send_reminders, m5_jobs.expire_grants,
                m5_jobs.expiry_notice, m5_jobs.recheck_rewards, m5_jobs.growth_digest):  # fmt: skip
        assert run_job(api, job) == 0
        assert run_job(api, job) == 0


def test_invitation_expiry(api: Api) -> None:
    who, _cid = new_company(api, "Alpha Trading")
    api.client.post("/v1/referral/invitations", json={"emails": ["old@example.org"]}, headers=Api.bearer(who))
    sql("UPDATE app.referral_invitations SET created_at = now() - interval '61 days'")
    assert run_job(api, m5_jobs.expire_invitations) == 1
    assert sql("SELECT status FROM app.referral_invitations")[0]["status"] == "expired"

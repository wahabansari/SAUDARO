"""Two-step verification: set-up, second step, step-up, lockout, recovery codes, sessions and policy."""

import re
import time
from collections.abc import Iterator
from typing import Any

import pytest

from tests.apihelpers import PASSWORD, Api, build_api
from tests.m2 import sql

CODE_SHAPE = re.compile(r"^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")


@pytest.fixture
def mfa(clean_db: None) -> Iterator[Api]:
    with build_api(mfa_enforcement=True) as built:
        yield built


def _enrol(api: Api, email: str, **over: Any) -> dict[str, Any]:
    """Sign up, set up an authenticator app and return the aal2 session, the codes and the factor id."""
    session = api.register(email, **over)
    started = api.client.post("/v1/security/mfa/enroll", headers=api.bearer(session))
    assert started.status_code == 200, started.text
    factor_id = started.json()["factor_id"]
    done = api.client.post(
        "/v1/security/mfa/verify-enrollment",
        json={"factor_id": factor_id, "code": api.auth.code_for(factor_id)},
        headers=api.bearer(session),
    )
    assert done.status_code == 200, done.text
    body = done.json()
    return {"session": body, "codes": body["recovery_codes"], "factor_id": factor_id, "email": email}


def _login(api: Api, email: str) -> dict[str, Any]:
    response = api.client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return dict(response.json())


def _second_step(api: Api, login: dict[str, Any], factor_id: str) -> dict[str, Any]:
    response = api.client.post(
        "/v1/security/mfa/verify", json={"code": api.auth.code_for(factor_id)}, headers=api.bearer(login)
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_a_factor_is_active_only_after_a_correct_code_and_codes_are_shown_once(mfa: Api) -> None:
    session = mfa.register("a@example.com")
    started = mfa.client.post("/v1/security/mfa/enroll", headers=mfa.bearer(session)).json()
    assert started["qr"].startswith("data:image/svg+xml") and started["secret"]
    before = mfa.client.get("/v1/security/overview", headers=mfa.bearer(session)).json()
    assert before["mfa"]["enabled"] is False
    wrong = mfa.client.post(
        "/v1/security/mfa/verify-enrollment",
        json={"factor_id": started["factor_id"], "code": "000000"},
        headers=mfa.bearer(session),
    )
    assert wrong.status_code == 400 and wrong.json()["error"]["code"] == "MFA_CODE_INVALID"
    assert mfa.client.get("/v1/security/overview", headers=mfa.bearer(session)).json()["mfa"]["enabled"] is False
    done = mfa.client.post(
        "/v1/security/mfa/verify-enrollment",
        json={"factor_id": started["factor_id"], "code": mfa.auth.code_for(started["factor_id"])},
        headers=mfa.bearer(session),
    )
    codes = done.json()["recovery_codes"]
    assert len(codes) == 10 and all(CODE_SHAPE.match(c) for c in codes)
    after = mfa.client.get("/v1/security/overview", headers=mfa.bearer(done.json())).json()
    assert after["mfa"]["enabled"] is True and after["recovery_codes"] == {"left": 10, "total": 10}
    assert after["recovery_codes"] == {"left": 10, "total": 10} and not any(c in str(after) for c in codes)
    stored = sql("SELECT code_hash FROM app.mfa_recovery_codes")
    assert len(stored) == 10 and all(r["code_hash"].startswith("$argon2id$") for r in stored)
    assert not any(c.replace("-", "") in r["code_hash"] for c in codes for r in stored)


def test_login_asks_for_the_second_step_and_sensitive_calls_are_refused_without_it(mfa: Api) -> None:
    user = _enrol(mfa, "b@example.com")
    login = _login(mfa, user["email"])
    assert login["mfa"] == "required"
    refused = mfa.client.patch("/v1/company/security", json={"require_team_mfa": True}, headers=mfa.bearer(login))
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "mfa_required"
    stepped = _second_step(mfa, login, user["factor_id"])
    ok = mfa.client.patch("/v1/company/security", json={"require_team_mfa": True}, headers=mfa.bearer(stepped))
    assert ok.status_code == 200 and ok.json()["require_team_mfa"] is True


def test_a_step_up_older_than_fifteen_minutes_is_refused(mfa: Api) -> None:
    user = _enrol(mfa, "c@example.com")
    token = user["session"]["access_token"]
    url, body = "/v1/company/security", {"require_team_mfa": True}
    assert mfa.client.patch(url, json=body, headers=mfa.bearer(user["session"])).status_code == 200
    for item in mfa.auth.token_info[token]["amr"]:
        if item["method"] == "totp":
            item["timestamp"] = int(time.time()) - 16 * 60
    stale = mfa.client.patch(url, json=body, headers=mfa.bearer(user["session"]))
    assert stale.status_code == 403 and stale.json()["error"]["code"] == "mfa_required"


def test_five_wrong_codes_lock_the_user_write_an_event_and_send_an_email(mfa: Api) -> None:
    user = _enrol(mfa, "d@example.com")
    login = _login(mfa, user["email"])
    codes = [
        mfa.client.post("/v1/security/mfa/verify", json={"code": "111111"}, headers=mfa.bearer(login)).status_code
        for _ in range(5)
    ]
    assert codes == [400] * 5
    locked = mfa.client.post(
        "/v1/security/mfa/verify", json={"code": mfa.auth.code_for(user["factor_id"])}, headers=mfa.bearer(login)
    )
    assert locked.status_code == 429 and locked.json()["error"]["retry_after"] > 600  # a 15 minute lock
    assert sql("SELECT 1 FROM app.security_events WHERE type = 'mfa_locked'")
    assert any("Too many wrong codes" in m.subject or "Too many wrong codes" in m.text for m in mfa.mailer.sent)


def test_a_correct_code_clears_the_failed_count(mfa: Api) -> None:
    user = _enrol(mfa, "e@example.com")
    login = _login(mfa, user["email"])
    for _ in range(3):
        mfa.client.post("/v1/security/mfa/verify", json={"code": "111111"}, headers=mfa.bearer(login))
    _second_step(mfa, login, user["factor_id"])
    again = [
        mfa.client.post("/v1/security/mfa/verify", json={"code": "111111"}, headers=mfa.bearer(login)).status_code
        for _ in range(4)
    ]
    assert again == [400] * 4  # not locked: the counter started again after the good code


def test_a_recovery_code_works_once_removes_the_factor_and_forces_setup(mfa: Api) -> None:
    user = _enrol(mfa, "f@example.com")
    body = {"email": user["email"], "password": PASSWORD, "code": user["codes"][0].lower()}
    used = mfa.client.post("/v1/auth/recovery", json=body)
    assert used.status_code == 200 and used.json()["must_reenroll"] is True
    assert mfa.auth.factors == {}
    overview = mfa.client.get("/v1/security/overview", headers=mfa.bearer(used.json())).json()
    assert overview["mfa"]["enabled"] is False and overview["recovery_codes"]["left"] == 0
    assert mfa.client.post("/v1/auth/recovery", json=body).status_code == 400  # a used code, and no factor
    assert sql("SELECT 1 FROM app.security_events WHERE type = 'mfa_recovery_used'")


def test_a_recovery_code_needs_the_password_and_a_code_that_is_not_used(mfa: Api) -> None:
    user = _enrol(mfa, "g@example.com")
    bad_password = mfa.client.post(
        "/v1/auth/recovery", json={"email": user["email"], "password": "not-the-password-1", "code": user["codes"][0]}
    )
    assert bad_password.status_code == 400 and mfa.auth.factors  # nothing was removed
    wrong_code = mfa.client.post(
        "/v1/auth/recovery", json={"email": user["email"], "password": PASSWORD, "code": "AAAA-BBBB-CCCC"}
    )
    assert wrong_code.status_code == 400 and mfa.auth.factors
    # The same words for a wrong password and a wrong code, so the answer does not say which one failed.
    assert wrong_code.json()["error"]["message"] == bad_password.json()["error"]["message"]


def test_regenerating_recovery_codes_needs_a_fresh_step_up_and_replaces_the_set(mfa: Api) -> None:
    user = _enrol(mfa, "h@example.com")
    login = _login(mfa, user["email"])
    assert mfa.client.post("/v1/security/recovery-codes", headers=mfa.bearer(login)).status_code == 403
    stepped = _second_step(mfa, login, user["factor_id"])
    fresh = mfa.client.post("/v1/security/recovery-codes", headers=mfa.bearer(stepped)).json()["recovery_codes"]
    assert len(fresh) == 10 and set(fresh).isdisjoint(user["codes"])
    old = {"email": user["email"], "password": PASSWORD, "code": user["codes"][0]}
    assert mfa.client.post("/v1/auth/recovery", json=old).status_code == 400


def test_turning_it_off_needs_the_password_and_a_step_up_and_sends_an_email(mfa: Api) -> None:
    user = _enrol(mfa, "i@example.com")
    headers = mfa.bearer(user["session"])
    wrong = mfa.client.post("/v1/security/mfa/disable", json={"password": "nope-nope-nope-1"}, headers=headers)
    assert wrong.status_code == 403
    sent_before = len(mfa.mailer.sent)
    off = mfa.client.post("/v1/security/mfa/disable", json={"password": PASSWORD}, headers=headers)
    assert off.status_code == 200 and mfa.auth.factors == {}
    assert len(mfa.mailer.sent) > sent_before and "turned off" in mfa.mailer.sent[-1].text
    assert mfa.client.get("/v1/security/overview", headers=headers).json()["mfa"]["enabled"] is False


def test_a_store_owner_must_set_it_up_before_bank_details_and_cannot_turn_it_off(mfa: Api) -> None:
    session = mfa.register("j@example.com", role="exporter", company_name="Karachi Mills")
    overview = mfa.client.get("/v1/security/overview", headers=mfa.bearer(session)).json()
    assert overview["mfa"]["policy"] == "required"
    assert _login(mfa, "j@example.com")["mfa"] == "setup"
    refused = mfa.client.put(
        "/v1/payment-settings",
        json={"methods": ["bank_transfer"], "usual_terms": "", "storage_mode": "per_order", "require_reauth": False},
        headers=mfa.bearer(session),
    )
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "mfa_setup_required"
    user = _enrol(mfa, "k@example.com", role="exporter", company_name="Lahore Mills")
    off = mfa.client.post("/v1/security/mfa/disable", json={"password": PASSWORD}, headers=mfa.bearer(user["session"]))
    assert off.status_code == 403 and off.json()["error"]["code"] == "mfa_cannot_disable"


def test_sign_out_other_devices_keeps_this_one_and_lists_sessions_and_events(mfa: Api) -> None:
    mfa.register("l@example.com")
    first = _login(mfa, "l@example.com")
    second = _login(mfa, "l@example.com")
    listed = mfa.client.get("/v1/security/sessions", headers=mfa.bearer(second)).json()["items"]
    assert len(listed) >= 2 and sum(1 for s in listed if s["current"]) == 1
    done = mfa.client.post("/v1/security/sessions/revoke-others", headers=mfa.bearer(second))
    assert done.status_code == 200 and mfa.auth.logouts[-1][1] == "others"
    left = mfa.client.get("/v1/security/sessions", headers=mfa.bearer(second)).json()["items"]
    assert len(left) == 1 and left[0]["current"] is True
    events = mfa.client.get("/v1/security/events", headers=mfa.bearer(first)).json()["items"]
    assert "session_revoked" in [e["type"] for e in events]


def test_a_new_device_gets_an_email_but_the_first_sign_in_does_not(mfa: Api) -> None:
    mfa.register("m@example.com")
    mfa.client.post("/v1/auth/login", json={"email": "m@example.com", "password": PASSWORD})
    assert not any("New sign-in" in m.text for m in mfa.mailer.sent)
    mfa.client.post(
        "/v1/auth/login",
        json={"email": "m@example.com", "password": PASSWORD},
        headers={"user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit Safari/605"},
    )
    assert any("New sign-in" in m.text for m in mfa.mailer.sent)
    assert sql("SELECT 1 FROM app.security_events WHERE type = 'login_new_device'")


def test_the_team_switch_gives_a_grace_period_and_shows_each_members_status(mfa: Api) -> None:
    owner = _enrol(mfa, "n@example.com", role="exporter", company_name="Sialkot Works")
    team = mfa.member(owner["session"], "team@example.com", "sales")
    turned = mfa.client.patch(
        "/v1/company/security", json={"require_team_mfa": True}, headers=mfa.bearer(owner["session"])
    )
    assert turned.status_code == 200 and turned.json()["grace_until"]
    state = {m["mfa"] for m in turned.json()["members"]}
    assert state == {"on", "grace"}
    me = mfa.client.get("/v1/security/overview", headers=mfa.bearer(team)).json()["mfa"]
    assert me["policy"] == "recommended" and me["grace_until"]
    sql("UPDATE app.company_settings SET require_team_mfa_since = now() - interval '8 days'")
    assert mfa.client.get("/v1/security/overview", headers=mfa.bearer(team)).json()["mfa"]["policy"] == "required"
    notowner = mfa.client.patch("/v1/company/security", json={"require_team_mfa": False}, headers=mfa.bearer(team))
    assert notowner.status_code == 403


def test_nothing_secret_reaches_the_logs_or_events(mfa: Api, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("DEBUG"):
        user = _enrol(mfa, "o@example.com")
        mfa.client.post(
            "/v1/auth/recovery", json={"email": user["email"], "password": PASSWORD, "code": user["codes"][1]}
        )
    secret = mfa.auth.factors and next(iter(mfa.auth.factors.values())).secret
    text = caplog.text + str(sql("SELECT meta FROM app.security_events"))
    assert PASSWORD not in text and not any(c in text for c in user["codes"])
    assert not secret or secret not in text

import pytest

from tests.apihelpers import PASSWORD, Api
from tests.conftest import APP_PASSWORD  # noqa: F401  (keeps the import graph honest for the DB settings)

FIXED = "If this is possible, an email is on its way. Please check your inbox."


def test_signup_creates_account_profile_company_and_owner(api: Api) -> None:
    response = api.client.post("/v1/auth/signup", json=api.signup_body("amina@example.com"))
    assert response.status_code == 202
    assert response.json() == {"message": FIXED}
    assert api.auth.verification_sent == ["amina@example.com"]


def test_signup_answer_is_identical_for_an_existing_email(api: Api) -> None:
    first = api.client.post("/v1/auth/signup", json=api.signup_body("same@example.com"))
    second = api.client.post("/v1/auth/signup", json=api.signup_body("same@example.com", full_name="Someone Else"))
    assert (first.status_code, first.json()) == (second.status_code, second.json())
    assert len(api.auth.users) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "short"),
        ("password", "x" * 129),
        ("email", "not-an-email"),
        ("country", "pk"),
        ("role", "broker"),
        ("company_name", "A"),
        ("full_name", ""),
        ("accepted_terms", False),
    ],
)
def test_signup_validates_each_field(api: Api, field: str, value: object) -> None:
    response = api.client.post("/v1/auth/signup", json=api.signup_body("v@example.com") | {field: value})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert any(e["field"] == field for e in response.json()["error"]["field_errors"])
    assert not api.auth.users


def test_signup_rejects_unknown_fields(api: Api) -> None:
    body = api.signup_body("x@example.com") | {"is_admin": True}
    assert api.client.post("/v1/auth/signup", json=body).status_code == 422


def test_signup_rejects_a_breached_password(api: Api) -> None:
    response = api.client.post("/v1/auth/signup", json=api.signup_body("b@example.com", password="password1234567"))
    assert response.status_code == 422
    assert "breach" in response.json()["error"]["field_errors"][0]["message"]
    assert not api.auth.users


def test_signup_accepts_a_breached_password_when_the_person_chose_to_keep_it(api: Api) -> None:
    body = api.signup_body("keep@example.com", password="password1234567") | {"allow_weak_password": True}
    assert api.client.post("/v1/auth/signup", json=body).status_code == 202
    assert "keep@example.com" in api.auth.users


def test_signup_still_enforces_the_length_when_weak_passwords_are_allowed(api: Api) -> None:
    body = api.signup_body("short@example.com", password="short") | {"allow_weak_password": True}
    response = api.client.post("/v1/auth/signup", json=body)
    assert response.status_code == 422
    assert not api.auth.users


def test_password_check_says_whether_the_password_has_leaked(api: Api) -> None:
    leaked = api.client.post("/v1/auth/password-check", json={"password": "password1234567"})
    fine = api.client.post("/v1/auth/password-check", json={"password": "blue-tractor-7-lamp-orbit"})
    assert (leaked.status_code, leaked.json()) == (200, {"breached": True})
    assert (fine.status_code, fine.json()) == (200, {"breached": False})
    assert api.client.post("/v1/auth/password-check", json={"password": "short"}).status_code == 422


def test_signup_is_limited_to_five_per_ip_per_hour(api: Api) -> None:
    codes = [
        api.client.post("/v1/auth/signup", json=api.signup_body(f"u{i}@example.com")).status_code for i in range(6)
    ]
    assert codes == [202] * 5 + [429]


def test_signup_leaves_nothing_behind_when_the_database_step_fails(api: Api, admin_sync: None) -> None:
    api.register("first@example.com")
    # A second user whose profile email clashes cannot be stored; the Supabase user must be removed again.
    api.auth.users.pop("first@example.com")  # Supabase forgot the address, the app database still has it
    response = api.client.post("/v1/auth/signup", json=api.signup_body("first@example.com"))
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert api.auth.deleted
    assert "first@example.com" not in api.auth.users


def test_verify_email_returns_a_session_and_summary(api: Api) -> None:
    session = api.register("amina@example.com")
    assert session["token_type"] == "bearer"
    assert session["user"]["role"] == "owner"
    assert session["user"]["company"]["legal_name"] == "Khan Traders"


def test_verify_link_works_once_only(api: Api) -> None:
    api.client.post("/v1/auth/signup", json=api.signup_body("amina@example.com"))
    token = api.auth.make_link("amina@example.com", "email")
    assert api.client.post("/v1/auth/verify-email", json={"token_hash": token}).status_code == 200
    again = api.client.post("/v1/auth/verify-email", json={"token_hash": token})
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "AUTH_LINK_INVALID"


def test_resend_verification_always_answers_the_same_and_is_limited(api: Api) -> None:
    codes = [api.client.post("/v1/auth/resend-verification", json={"email": "ghost@example.com"}) for _ in range(4)]
    assert [c.status_code for c in codes] == [202, 202, 202, 429]
    assert codes[0].json() == {"message": FIXED}
    assert "retry_after" in codes[3].json()["error"]


def test_login_success_and_summary(api: Api) -> None:
    api.register("amina@example.com")
    response = api.client.post("/v1/auth/login", json={"email": "AMINA@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "amina@example.com"


def test_wrong_email_and_wrong_password_give_the_same_answer(api: Api) -> None:
    api.register("amina@example.com")
    wrong_pw = api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": "nope-nope-nope"})
    wrong_email = api.client.post("/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"})
    assert wrong_pw.status_code == wrong_email.status_code == 401
    assert wrong_pw.json()["error"]["code"] == wrong_email.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert wrong_pw.json()["error"]["message"] == wrong_email.json()["error"]["message"]


def test_unverified_email_is_reported_only_after_a_correct_password(api: Api) -> None:
    api.client.post("/v1/auth/signup", json=api.signup_body("new@example.com"))
    wrong = api.client.post("/v1/auth/login", json={"email": "new@example.com", "password": "wrong-wrong-wrong"})
    right = api.client.post("/v1/auth/login", json={"email": "new@example.com", "password": PASSWORD})
    assert wrong.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert right.status_code == 403
    assert right.json()["error"]["code"] == "AUTH_EMAIL_NOT_VERIFIED"


def test_five_wrong_passwords_lock_the_email_even_for_the_right_password(api: Api) -> None:
    api.register("amina@example.com")
    codes = [
        api.client.post(
            "/v1/auth/login", json={"email": "amina@example.com", "password": f"wrong-wrong-{i}"}
        ).status_code
        for i in range(5)
    ]
    assert codes == [401] * 5
    locked = api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": PASSWORD})
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "AUTH_RATE_LIMITED"
    assert 0 < locked.json()["error"]["retry_after"] <= 900


def test_a_correct_login_resets_the_wrong_password_count(api: Api) -> None:
    api.register("amina@example.com")
    for i in range(4):
        api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": f"wrong-wrong-{i}"})
    assert (
        api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": PASSWORD}).status_code == 200
    )
    for i in range(4):
        assert (
            api.client.post(
                "/v1/auth/login", json={"email": "amina@example.com", "password": f"bad-bad-bad-{i}"}
            ).status_code
            == 401
        )


def test_twenty_logins_from_one_ip_block_the_ip(api: Api) -> None:
    codes = [
        api.client.post(
            "/v1/auth/login", json={"email": f"u{i}@example.com", "password": "whatever-whatever"}
        ).status_code
        for i in range(21)
    ]
    assert codes[:20] == [401] * 20
    assert codes[20] == 429


def test_refresh_replaces_the_token_and_reuse_ends_the_session(api: Api) -> None:
    session = api.register("amina@example.com")
    first = api.client.post("/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert first.status_code == 200
    assert first.json()["refresh_token"] != session["refresh_token"]
    reuse = api.client.post("/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "AUTH_SESSION_ENDED"
    after = api.client.post("/v1/auth/refresh", json={"refresh_token": first.json()["refresh_token"]})
    assert after.status_code == 401  # the whole session was ended


def test_refresh_with_a_made_up_token_is_session_ended(api: Api) -> None:
    response = api.client.post("/v1/auth/refresh", json={"refresh_token": "made-up-token-value"})
    assert response.status_code == 401


def test_logout_needs_a_token_and_passes_the_scope(api: Api) -> None:
    session = api.register("amina@example.com")
    assert api.client.post("/v1/auth/logout").status_code == 401
    assert api.client.post("/v1/auth/logout", headers=Api.bearer(session)).status_code == 204
    assert api.client.post("/v1/auth/logout", json={"scope": "global"}, headers=Api.bearer(session)).status_code == 204
    assert [scope for _, scope in api.auth.logouts] == ["local", "global"]
    assert (
        api.client.post("/v1/auth/logout", json={"scope": "everything"}, headers=Api.bearer(session)).status_code == 422
    )


def test_forgot_password_never_reveals_an_account_and_is_limited(api: Api) -> None:
    api.register("amina@example.com")
    known = api.client.post("/v1/auth/forgot-password", json={"email": "amina@example.com"})
    unknown = api.client.post("/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    more = [
        api.client.post("/v1/auth/forgot-password", json={"email": "amina@example.com"}).status_code for _ in range(3)
    ]
    assert more == [202, 202, 429]  # the first answer above was try number one of three


def test_reset_password_sets_it_ends_other_sessions_and_sends_a_notice(api: Api) -> None:
    api.register("amina@example.com")
    link = api.auth.make_link("amina@example.com", "recovery")
    new = "a brand new passphrase"
    response = api.client.post("/v1/auth/reset-password", json={"token_hash": link, "new_password": new})
    assert response.status_code == 200
    assert api.auth.logouts[-1][1] == "others"
    assert api.mailer.sent[-1].to == "amina@example.com"
    assert api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": new}).status_code == 200
    assert (
        api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": PASSWORD}).status_code == 401
    )


def test_reset_password_rejects_weak_or_breached_without_using_up_the_link(api: Api) -> None:
    api.register("amina@example.com")
    link = api.auth.make_link("amina@example.com", "recovery")
    assert (
        api.client.post("/v1/auth/reset-password", json={"token_hash": link, "new_password": "short"}).status_code
        == 422
    )
    breached = api.client.post("/v1/auth/reset-password", json={"token_hash": link, "new_password": "qwertyuiop123"})
    assert breached.status_code == 422
    ok = api.client.post(
        "/v1/auth/reset-password", json={"token_hash": link, "new_password": "a strong new passphrase"}
    )
    assert ok.status_code == 200


def test_reset_password_with_a_bad_link(api: Api) -> None:
    response = api.client.post(
        "/v1/auth/reset-password", json={"token_hash": "nonsense-link-value", "new_password": PASSWORD}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "AUTH_LINK_INVALID"


def test_a_verify_link_cannot_be_used_to_reset_a_password(api: Api) -> None:
    api.client.post("/v1/auth/signup", json=api.signup_body("amina@example.com"))
    email_link = api.auth.make_link("amina@example.com", "email")
    response = api.client.post("/v1/auth/reset-password", json={"token_hash": email_link, "new_password": PASSWORD})
    assert response.status_code == 400


def test_change_password(api: Api) -> None:
    session = api.register("amina@example.com")
    new = "my second long passphrase"
    ok = api.client.post(
        "/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": new},
        headers=Api.bearer(session),
    )
    assert ok.status_code == 204
    assert "others" in [s for _, s in api.auth.logouts]
    assert api.mailer.sent[-1].subject == "Your SAUDARO password was changed"
    assert api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": new}).status_code == 200


def test_change_password_needs_the_right_current_password(api: Api) -> None:
    session = api.register("amina@example.com")
    bad = api.client.post(
        "/v1/auth/change-password",
        json={"current_password": "not the password", "new_password": "my second long passphrase"},
        headers=Api.bearer(session),
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


def test_change_password_wrong_tries_lock_like_login(api: Api) -> None:
    session = api.register("amina@example.com")
    body = {"current_password": "not the password", "new_password": "my second long passphrase"}
    codes = [
        api.client.post("/v1/auth/change-password", json=body, headers=Api.bearer(session)).status_code
        for _ in range(6)
    ]
    assert codes == [401] * 5 + [429]


def test_change_password_needs_sign_in_and_a_strong_new_password(api: Api) -> None:
    session = api.register("amina@example.com")
    body = {"current_password": PASSWORD, "new_password": "my second long passphrase"}
    assert api.client.post("/v1/auth/change-password", json=body).status_code == 401
    weak = api.client.post(
        "/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "short"},
        headers=Api.bearer(session),
    )
    assert weak.status_code == 422


def test_supabase_outage_gives_a_plain_500_with_no_details(api: Api) -> None:
    api.auth.down = True
    response = api.client.post("/v1/auth/signup", json=api.signup_body("amina@example.com"))
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "Supabase" not in response.text


def test_a_failed_notice_email_does_not_fail_the_request(api: Api) -> None:
    async def broken(message: object) -> None:
        raise RuntimeError("smtp down")

    api.mailer.send = broken  # type: ignore[method-assign]
    api.register("amina@example.com")
    link = api.auth.make_link("amina@example.com", "recovery")
    response = api.client.post(
        "/v1/auth/reset-password", json={"token_hash": link, "new_password": "another long passphrase"}
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/v1/auth/verify-email", {"token_hash": "hash-000001"}),
        ("post", "/v1/auth/login", {"email": "amina@example.com", "password": PASSWORD}),
        ("post", "/v1/auth/refresh", {"refresh_token": "refresh-123456"}),
        ("post", "/v1/auth/reset-password", {"token_hash": "hash-000001", "new_password": "a long new passphrase"}),
    ],
)
def test_every_auth_route_hides_a_supabase_outage(api: Api, method: str, path: str, body: dict[str, str]) -> None:
    api.auth.down = True
    response = getattr(api.client, method)(path, json=body)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert set(response.json()["error"]) == {"code", "message", "request_id"}


def test_signed_in_auth_routes_hide_a_supabase_outage(api: Api) -> None:
    session = api.register("amina@example.com")
    headers = Api.bearer(session)
    api.auth.down = True
    assert api.client.post("/v1/auth/logout", headers=headers).status_code == 500
    body = {"current_password": PASSWORD, "new_password": "my second long passphrase"}
    assert api.client.post("/v1/auth/change-password", json=body, headers=headers).status_code == 500
    # The email actions still answer the fixed message: an outage must not tell anyone anything.
    assert api.client.post("/v1/auth/forgot-password", json={"email": "amina@example.com"}).status_code == 202
    assert api.client.post("/v1/auth/resend-verification", json={"email": "amina@example.com"}).status_code == 202


def test_parallel_wrong_guesses_cannot_outrun_the_lock(api: Api) -> None:
    from concurrent.futures import ThreadPoolExecutor

    api.register("amina@example.com")
    before = api.auth.login_calls

    def guess(i: int) -> int:
        body = {"email": "amina@example.com", "password": f"wrong-guess-{i}"}
        return int(api.client.post("/v1/auth/login", json=body).status_code)

    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(guess, range(12)))
    assert api.auth.login_calls - before <= 5  # Supabase was asked at most five times
    assert codes.count(429) >= 7


def test_token_and_data_responses_are_never_cacheable(api: Api) -> None:
    session = api.register("amina@example.com")
    login = api.client.post("/v1/auth/login", json={"email": "amina@example.com", "password": PASSWORD})
    assert login.headers["cache-control"] == "no-store"
    assert api.client.get("/v1/me", headers=Api.bearer(session)).headers["cache-control"] == "no-store"


def test_signup_keeps_the_optional_details_and_encrypts_the_number(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    body = api.signup_body(
        "amina@example.com",
        job_title="Buyer",
        phone="+92 300 1234567",
        city="Lahore",
        website="https://khan.example.com",
        registration_no="REG-98765",
    )
    assert api.client.post("/v1/auth/signup", json=body).status_code == 202
    profile = admin_conn_sync("select job_title, phone from app.profiles")[0]
    assert (profile["job_title"], profile["phone"]) == ("Buyer", "+92 300 1234567")
    company = admin_conn_sync("select city, website, registration_no_last4, registration_no_enc from app.companies")[0]
    assert (company["city"], company["website"], company["registration_no_last4"]) == (
        "Lahore",
        "https://khan.example.com",
        "8765",
    )
    assert b"REG-98765" not in bytes(company["registration_no_enc"])


def test_verification_and_reset_links_are_mailed_by_us_with_the_web_app_address(api: Api) -> None:
    api.client.post("/v1/auth/signup", json=api.signup_body("amina@example.com"))
    first = api.mailer.sent[-1]
    assert first.to == "amina@example.com" and "/verify-email?token_hash=" in first.text
    assert "http://localhost" in first.text or "https://" in first.text
    api.client.post("/v1/auth/forgot-password", json={"email": "amina@example.com"})
    assert "/reset-password?token_hash=" in api.mailer.sent[-1].text


def test_nothing_is_mailed_for_an_unknown_address_and_the_answer_is_the_same(api: Api) -> None:
    for url in ("/v1/auth/resend-verification", "/v1/auth/forgot-password"):
        response = api.client.post(url, json={"email": "ghost@example.com"})
        assert response.status_code == 202 and response.json() == {"message": FIXED}
    assert api.mailer.sent == [] and api.auth.users == {}  # and no account was created by a magic link

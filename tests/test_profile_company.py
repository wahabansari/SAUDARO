import pytest

from tests.apihelpers import Api


def test_me_requires_sign_in(api: Api) -> None:
    assert api.client.get("/v1/me").status_code == 401
    assert api.client.get("/v1/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert api.client.get("/v1/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_get_me_returns_profile_company_and_role(api: Api) -> None:
    session = api.register("amina@example.com")
    body = api.client.get("/v1/me", headers=Api.bearer(session)).json()
    assert body["profile"]["full_name"] == "Amina Khan"
    assert body["profile"]["email"] == "amina@example.com"
    assert body["profile"]["display_currency"] == "USD"
    assert body["role"] == "owner"
    assert body["company"]["legal_name"] == "Khan Traders"


def test_patch_me_updates_only_the_sent_fields(api: Api) -> None:
    session = api.register("amina@example.com")
    response = api.client.patch(
        "/v1/me",
        json={"job_title": "Buyer", "phone": "+92 300 1234567", "display_currency": "PKR", "time_zone": "Asia/Karachi"},
        headers=Api.bearer(session),
    )
    assert response.status_code == 200
    profile = response.json()["profile"]
    assert (profile["job_title"], profile["display_currency"], profile["time_zone"]) == ("Buyer", "PKR", "Asia/Karachi")
    assert profile["full_name"] == "Amina Khan"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"full_name": None},
        {"full_name": ""},
        {"full_name": "x" * 121},
        {"phone": "abc"},
        {"phone": "1" * 21},
        {"display_currency": "BTC"},
        {"language": "english"},
        {"time_zone": "Mars/Olympus"},
        {"email": "other@example.com"},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"role": "owner"},
    ],
)
def test_patch_me_rejects_bad_input(api: Api, body: dict[str, object]) -> None:
    session = api.register("amina@example.com")
    assert api.client.patch("/v1/me", json=body, headers=Api.bearer(session)).status_code == 422


def test_profile_changes_are_private_to_each_user(api: Api) -> None:
    a = api.register("a@example.com")
    b = api.register("b@example.com", company_name="Bee Exports")
    api.client.patch("/v1/me", json={"job_title": "Boss"}, headers=Api.bearer(a))
    assert api.client.get("/v1/me", headers=Api.bearer(b)).json()["profile"]["job_title"] is None


def test_notification_preferences_default_on_and_can_be_changed(api: Api) -> None:
    session = api.register("amina@example.com")
    headers = Api.bearer(session)
    first = api.client.get("/v1/me/notification-preferences", headers=headers).json()["preferences"]
    assert first and all(p["email_enabled"] for p in first)
    key = first[0]["event_key"]
    saved = api.client.put(
        "/v1/me/notification-preferences",
        json={"preferences": [{"event_key": key, "email_enabled": False}]},
        headers=headers,
    )
    assert saved.status_code == 200
    state = {p["event_key"]: p["email_enabled"] for p in saved.json()["preferences"]}
    assert state[key] is False
    assert all(v for k, v in state.items() if k != key)


@pytest.mark.parametrize(
    "preferences",
    [
        [{"event_key": "not_an_event", "email_enabled": True}],
        [{"event_key": "team_changes", "email_enabled": True}, {"event_key": "team_changes", "email_enabled": False}],
        [{"event_key": "team_changes", "email_enabled": "maybe"}],
        [{"event_key": "team_changes"}],
    ],
)
def test_notification_preferences_reject_bad_input(api: Api, preferences: list[dict[str, object]]) -> None:
    session = api.register("amina@example.com")
    response = api.client.put(
        "/v1/me/notification-preferences", json={"preferences": preferences}, headers=Api.bearer(session)
    )
    assert response.status_code == 422


def test_company_view_masks_the_numbers(api: Api) -> None:
    session = api.register("amina@example.com")
    headers = Api.bearer(session)
    body = {
        "legal_name": "Khan Traders Pvt Ltd",
        "kind": "both",
        "country": "PK",
        "city": "Karachi",
        "address": "12 Port Road",
        "website": "https://khan.example.com",
        "registration_no": "REG-123456789",
        "tax_no": "NTN 9876543-2",
    }
    put = api.client.put("/v1/company", json=body, headers=headers)
    assert put.status_code == 200
    company = put.json()
    assert company["registration_no_masked"] == "••••6789"
    assert company["tax_no_masked"] == "••••5432"
    assert "123456789" not in put.text
    assert "9876543" not in api.client.get("/v1/company", headers=headers).text


def test_numbers_are_encrypted_in_the_database(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    session = api.register("amina@example.com")
    api.client.put(
        "/v1/company",
        json={"legal_name": "Khan Traders", "kind": "both", "country": "PK", "registration_no": "REG-123456789"},
        headers=Api.bearer(session),
    )
    stored = admin_conn_sync("SELECT registration_no_enc FROM app.companies")
    assert stored and b"123456789" not in bytes(stored[0]["registration_no_enc"])


def test_company_put_keeps_numbers_when_they_are_left_out(api: Api) -> None:
    session = api.register("amina@example.com")
    headers = Api.bearer(session)
    base = {"legal_name": "Khan Traders", "kind": "both", "country": "PK"}
    api.client.put("/v1/company", json=base | {"tax_no": "TAX-0000-1111"}, headers=headers)
    again = api.client.put("/v1/company", json=base | {"city": "Lahore"}, headers=headers).json()
    assert again["tax_no_masked"] == "••••1111"
    assert again["city"] == "Lahore"


@pytest.mark.parametrize(
    "change",
    [
        {"legal_name": "A"},
        {"kind": "broker"},
        {"country": "Pakistan"},
        {"website": "ftp://x.example.com"},
        {"website": "javascript:alert(1)"},
        {"city": "c" * 101},
        {"registration_no": "x"},
        {"status": "verified"},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"company_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
def test_company_put_rejects_bad_input(api: Api, change: dict[str, object]) -> None:
    session = api.register("amina@example.com")
    body = {"legal_name": "Khan Traders", "kind": "both", "country": "PK"} | change
    assert api.client.put("/v1/company", json=body, headers=Api.bearer(session)).status_code == 422


def test_owner_and_admin_can_reveal_numbers_and_each_reveal_is_logged(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    owner = api.register("amina@example.com")
    api.client.put(
        "/v1/company",
        json={
            "legal_name": "Khan Traders",
            "kind": "both",
            "country": "PK",
            "registration_no": "REG-123456789",
            "tax_no": "TAX-42",
        },
        headers=Api.bearer(owner),
    )
    revealed = api.client.post("/v1/company/reveal-numbers", headers=Api.bearer(owner))
    assert revealed.status_code == 200
    assert revealed.json() == {"registration_no": "REG-123456789", "tax_no": "TAX-42"}
    assert revealed.headers["cache-control"] == "no-store"
    admin = api.member(owner, "admin@example.com", "admin")
    assert api.client.post("/v1/company/reveal-numbers", headers=Api.bearer(admin)).status_code == 200
    logged = admin_conn_sync("SELECT metadata::text AS m FROM app.audit_log WHERE action = 'company.numbers_revealed'")
    assert len(logged) == 2
    assert all("REG-123456789" not in r["m"] for r in logged)


def test_company_changes_are_audited_without_values(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    session = api.register("amina@example.com")
    api.client.put(
        "/v1/company",
        json={"legal_name": "Khan Traders", "kind": "both", "country": "PK", "tax_no": "SECRET-TAX-99"},
        headers=Api.bearer(session),
    )
    rows = admin_conn_sync("SELECT metadata::text AS m FROM app.audit_log WHERE action = 'company.updated'")
    assert rows and "SECRET-TAX-99" not in rows[0]["m"] and "tax_no" in rows[0]["m"]


@pytest.mark.parametrize("role", ["sales", "viewer"])
def test_sales_and_viewer_can_read_but_not_change_or_reveal(api: Api, role: str) -> None:
    owner = api.register("amina@example.com")
    other = api.member(owner, f"{role}@example.com", role)
    headers = Api.bearer(other)
    assert api.client.get("/v1/company", headers=headers).status_code == 200
    assert api.client.get("/v1/company/members", headers=headers).status_code == 200
    body = {"legal_name": "Hacked Ltd", "kind": "both", "country": "PK"}
    assert api.client.put("/v1/company", json=body, headers=headers).status_code == 403
    assert api.client.post("/v1/company/reveal-numbers", headers=headers).status_code == 403
    assert api.client.get("/v1/company/invitations", headers=headers).status_code == 403
    assert api.client.get("/v1/company", headers=Api.bearer(owner)).json()["legal_name"] == "Khan Traders"


def test_admin_can_edit_the_company(api: Api) -> None:
    owner = api.register("amina@example.com")
    admin = api.member(owner, "admin@example.com", "admin")
    body = {"legal_name": "Renamed Ltd", "kind": "exporter", "country": "AE"}
    assert api.client.put("/v1/company", json=body, headers=Api.bearer(admin)).json()["legal_name"] == "Renamed Ltd"


def test_a_company_never_sees_another_companys_data(api: Api) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    b = api.register("b@example.com", company_name="Bravo Exports")
    assert api.client.get("/v1/company", headers=Api.bearer(a)).json()["legal_name"] == "Alpha Trading"
    assert api.client.get("/v1/company", headers=Api.bearer(b)).json()["legal_name"] == "Bravo Exports"
    members = api.client.get("/v1/company/members", headers=Api.bearer(a)).json()
    assert [m["email"] for m in members] == ["a@example.com"]


def test_company_routes_need_a_company(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    session = api.register("amina@example.com")
    admin_conn_sync("UPDATE app.company_members SET status = 'removed'")
    assert api.client.get("/v1/company", headers=Api.bearer(session)).status_code == 403
    assert api.client.get("/v1/me", headers=Api.bearer(session)).json()["company"] is None


def test_signed_in_requests_are_limited_to_120_a_minute(api: Api) -> None:
    session = api.register("amina@example.com")
    headers = Api.bearer(session)
    codes = [api.client.get("/v1/me", headers=headers).status_code for _ in range(122)]
    assert codes[:120] == [200] * 120
    assert 429 in codes[120:]


def test_avatar_upload_is_checked_and_reencoded(api: Api) -> None:
    from tests.m2 import png

    session = api.register("amina@example.com")
    head = Api.bearer(session)
    ok = api.client.post("/v1/me/avatar", files={"file": ("me.png", png((600, 400)), "image/png")}, headers=head)
    assert ok.status_code == 200, ok.text
    profile = ok.json()["profile"]
    assert profile["avatar_path"].endswith("-256.webp") and profile["avatar_url"]
    assert api.client.get("/v1/me", headers=head).json()["profile"]["avatar_url"] == profile["avatar_url"]
    bad = api.client.post("/v1/me/avatar", files={"file": ("me.png", b"not an image", "image/png")}, headers=head)
    assert bad.status_code == 415
    big = api.client.post(
        "/v1/me/avatar", files={"file": ("me.png", b"\x89PNG" + b"0" * 2_200_000, "image/png")}, headers=head
    )
    assert big.status_code == 413
    other = api.register("bob@example.com")
    assert api.client.get("/v1/me", headers=Api.bearer(other)).json()["profile"]["avatar_url"] is None

from typing import Any

import pytest
from httpx import Response

from tests.apihelpers import PASSWORD, Api

UNKNOWN = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(autouse=True)
def _roomy_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are about invitations, not plans: the starter plan's single seat would stop them.
    The seat limit itself is tested in test_m5_growth.py."""

    async def no_limit(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr("saudaro_api.entitlements.check_seats", no_limit)


def _invite(api: Api, owner: dict[str, Any], email: str, role: str = "sales") -> Response:
    response: Response = api.client.post(
        "/v1/company/invitations", json={"email": email, "role": role}, headers=Api.bearer(owner)
    )
    return response


def _token(api: Api) -> str:
    return api.mailer.sent[-1].text.split("token=")[1].split()[0]


def test_invite_sends_an_email_and_stores_only_the_hash(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    owner = api.register("amina@example.com")
    response = _invite(api, owner, "New.Person@Example.com", "sales")
    assert response.status_code == 201
    assert response.json()["email"] == "new.person@example.com"
    message = api.mailer.sent[-1]
    assert message.to == "new.person@example.com" and "Khan Traders" in message.subject
    assert message.text.count("token=") == 1
    token = _token(api)
    rows = admin_conn_sync("SELECT token_hash FROM app.invitations")
    assert rows[0]["token_hash"] != token and len(rows[0]["token_hash"]) == 64
    assert token not in str(admin_conn_sync("SELECT metadata::text FROM app.audit_log"))


@pytest.mark.parametrize("role", ["owner", "boss", ""])
def test_an_invitation_can_never_create_an_owner(api: Api, role: str) -> None:
    owner = api.register("amina@example.com")
    assert _invite(api, owner, "x@example.com", role).status_code == 422


def test_invite_validates_the_email_and_unknown_fields(api: Api) -> None:
    owner = api.register("amina@example.com")
    headers = Api.bearer(owner)
    assert (
        api.client.post("/v1/company/invitations", json={"email": "bad", "role": "sales"}, headers=headers).status_code
        == 422
    )
    body = {"email": "x@example.com", "role": "sales", "company_id": UNKNOWN}
    assert api.client.post("/v1/company/invitations", json=body, headers=headers).status_code == 422


def test_inviting_an_existing_member_is_a_conflict(api: Api) -> None:
    owner = api.register("amina@example.com")
    assert _invite(api, owner, "amina@example.com").status_code == 409


def test_a_new_invite_cancels_the_older_one_for_the_same_address(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "x@example.com")
    old = _token(api)
    _invite(api, owner, "x@example.com", "viewer")
    open_ones = api.client.get("/v1/company/invitations", headers=Api.bearer(owner)).json()
    assert len(open_ones) == 1 and open_ones[0]["role"] == "viewer"
    assert api.client.post("/v1/invitations/accept", json={"token": old}).status_code == 410


def test_twenty_invitations_a_day_per_company(api: Api) -> None:
    owner = api.register("amina@example.com")
    codes = [_invite(api, owner, f"p{i}@example.com").status_code for i in range(21)]
    assert codes == [201] * 20 + [429]


def test_list_and_cancel_invitations(api: Api) -> None:
    owner = api.register("amina@example.com")
    headers = Api.bearer(owner)
    created = _invite(api, owner, "x@example.com").json()
    assert [i["id"] for i in api.client.get("/v1/company/invitations", headers=headers).json()] == [created["id"]]
    assert api.client.delete(f"/v1/company/invitations/{created['id']}", headers=headers).status_code == 204
    assert api.client.get("/v1/company/invitations", headers=headers).json() == []
    assert api.client.delete(f"/v1/company/invitations/{created['id']}", headers=headers).status_code == 404
    assert api.client.delete("/v1/company/invitations/not-a-uuid", headers=headers).status_code == 404
    assert api.client.post("/v1/invitations/accept", json={"token": _token(api)}).status_code == 410


def test_another_company_cannot_see_or_cancel_my_invitations(api: Api) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    b = api.register("b@example.com", company_name="Bravo Exports")
    invite_id = _invite(api, a, "x@example.com").json()["id"]
    assert api.client.get("/v1/company/invitations", headers=Api.bearer(b)).json() == []
    assert api.client.delete(f"/v1/company/invitations/{invite_id}", headers=Api.bearer(b)).status_code == 404
    assert len(api.client.get("/v1/company/invitations", headers=Api.bearer(a)).json()) == 1


def test_accept_creates_a_verified_account_with_the_invited_role(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com", "viewer")
    response = api.client.post(
        "/v1/invitations/accept",
        json={"token": _token(api), "full_name": "Mate", "password": PASSWORD, "accepted_terms": True},
    )
    assert response.status_code == 200
    assert response.json() == {"joined": True, "new_account": True}
    assert api.auth.users["mate@example.com"].confirmed  # the invitation proved the address
    login = api.client.post("/v1/auth/login", json={"email": "mate@example.com", "password": PASSWORD})
    assert login.json()["user"]["role"] == "viewer"
    assert login.json()["user"]["company"]["legal_name"] == "Khan Traders"


def test_an_invitation_works_only_once(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com")
    body = {"token": _token(api), "full_name": "Mate", "password": PASSWORD, "accepted_terms": True}
    assert api.client.post("/v1/invitations/accept", json=body).status_code == 200
    again = api.client.post("/v1/invitations/accept", json=body)
    assert again.status_code == 410 and again.json()["error"]["code"] == "INVITE_EXPIRED"


def test_accept_with_a_made_up_token_is_gone(api: Api) -> None:
    assert api.client.post("/v1/invitations/accept", json={"token": "x" * 40}).status_code == 410
    assert api.client.post("/v1/invitations/accept", json={"token": "short"}).status_code == 422


def test_an_expired_invitation_is_gone(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com")
    admin_conn_sync("UPDATE app.invitations SET expires_at = now() - interval '1 minute'")
    body = {"token": _token(api), "full_name": "Mate", "password": PASSWORD, "accepted_terms": True}
    assert api.client.post("/v1/invitations/accept", json=body).status_code == 410
    assert api.client.get("/v1/company/invitations", headers=Api.bearer(owner)).json() == []


def test_a_new_person_must_send_name_password_and_terms(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com")
    response = api.client.post("/v1/invitations/accept", json={"token": _token(api)})
    assert response.status_code == 422
    fields = {e["field"] for e in response.json()["error"]["field_errors"]}
    assert fields == {"full_name", "password", "accepted_terms"}
    # The failed attempt must not use the invitation up.
    ok = {"token": _token(api), "full_name": "Mate", "password": PASSWORD, "accepted_terms": True}
    assert api.client.post("/v1/invitations/accept", json=ok).status_code == 200


def test_accept_rejects_a_breached_password_and_keeps_the_invitation(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com")
    body = {"token": _token(api), "full_name": "Mate", "password": "password1234567", "accepted_terms": True}
    assert api.client.post("/v1/invitations/accept", json=body).status_code == 422
    assert api.client.post("/v1/invitations/accept", json=body | {"password": PASSWORD}).status_code == 200


def test_someone_who_already_has_a_company_gets_conflict_and_the_invite_stays_open(api: Api) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    api.register("b@example.com", company_name="Bravo Exports")
    _invite(api, a, "b@example.com")
    response = api.client.post("/v1/invitations/accept", json={"token": _token(api)})
    assert response.status_code == 409 and response.json()["error"]["code"] == "CONFLICT"
    assert len(api.client.get("/v1/company/invitations", headers=Api.bearer(a)).json()) == 1


def test_an_existing_account_without_a_company_can_join(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    a = api.register("a@example.com", company_name="Alpha Trading")
    api.register("b@example.com", company_name="Bravo Exports")
    admin_conn_sync(
        "UPDATE app.company_members SET status = 'removed' WHERE user_id = (SELECT id FROM app.profiles WHERE email = 'b@example.com')"
    )
    _invite(api, a, "b@example.com", "admin")
    response = api.client.post("/v1/invitations/accept", json={"token": _token(api)})
    assert response.status_code == 200 and response.json() == {"joined": True, "new_account": False}
    login = api.client.post("/v1/auth/login", json={"email": "b@example.com", "password": PASSWORD})
    assert login.json()["user"]["company"]["legal_name"] == "Alpha Trading"
    assert login.json()["user"]["role"] == "admin"


def test_team_list_shows_members_of_my_company_only(api: Api) -> None:
    owner = api.register("amina@example.com")
    api.member(owner, "mate@example.com", "sales")
    members = api.client.get("/v1/company/members", headers=Api.bearer(owner)).json()
    assert {(m["email"], m["role"]) for m in members} == {("amina@example.com", "owner"), ("mate@example.com", "sales")}


def test_only_the_owner_changes_roles(api: Api) -> None:
    owner = api.register("amina@example.com")
    admin = api.member(owner, "admin@example.com", "admin")
    sales = api.member(owner, "sales@example.com", "sales")
    sales_id = sales["user"]["id"]
    assert (
        api.client.patch(
            f"/v1/company/members/{sales_id}", json={"role": "viewer"}, headers=Api.bearer(admin)
        ).status_code
        == 403
    )
    assert (
        api.client.patch(
            f"/v1/company/members/{sales_id}", json={"role": "viewer"}, headers=Api.bearer(sales)
        ).status_code
        == 403
    )
    changed = api.client.patch(f"/v1/company/members/{sales_id}", json={"role": "viewer"}, headers=Api.bearer(owner))
    assert changed.status_code == 200 and changed.json()["role"] == "viewer"


def test_role_change_rejects_unknown_roles_and_unknown_members(api: Api) -> None:
    owner = api.register("amina@example.com")
    headers = Api.bearer(owner)
    assert (
        api.client.patch(f"/v1/company/members/{UNKNOWN}", json={"role": "viewer"}, headers=headers).status_code == 404
    )
    assert api.client.patch("/v1/company/members/nope", json={"role": "viewer"}, headers=headers).status_code == 404
    assert (
        api.client.patch(
            f"/v1/company/members/{owner['user']['id']}", json={"role": "god"}, headers=headers
        ).status_code
        == 422
    )


def test_the_last_owner_cannot_be_demoted_or_removed(api: Api) -> None:
    owner = api.register("amina@example.com")
    me = owner["user"]["id"]
    demote = api.client.patch(f"/v1/company/members/{me}", json={"role": "admin"}, headers=Api.bearer(owner))
    assert demote.status_code == 409 and demote.json()["error"]["code"] == "CONFLICT"
    assert api.client.delete(f"/v1/company/members/{me}", headers=Api.bearer(owner)).status_code == 409


def test_with_two_owners_one_can_step_down(api: Api) -> None:
    owner = api.register("amina@example.com")
    mate = api.member(owner, "mate@example.com", "admin")
    api.client.patch(f"/v1/company/members/{mate['user']['id']}", json={"role": "owner"}, headers=Api.bearer(owner))
    me = owner["user"]["id"]
    assert (
        api.client.patch(f"/v1/company/members/{me}", json={"role": "admin"}, headers=Api.bearer(owner)).status_code
        == 200
    )


def test_an_admin_cannot_remove_an_owner_but_can_remove_others(api: Api) -> None:
    owner = api.register("amina@example.com")
    admin = api.member(owner, "admin@example.com", "admin")
    sales = api.member(owner, "sales@example.com", "sales")
    assert api.client.delete(f"/v1/company/members/{owner['user']['id']}", headers=Api.bearer(admin)).status_code == 403
    assert api.client.delete(f"/v1/company/members/{sales['user']['id']}", headers=Api.bearer(admin)).status_code == 204
    emails = {m["email"] for m in api.client.get("/v1/company/members", headers=Api.bearer(owner)).json()}
    assert emails == {"amina@example.com", "admin@example.com"}


def test_sales_and_viewer_cannot_remove_or_invite(api: Api) -> None:
    owner = api.register("amina@example.com")
    sales = api.member(owner, "sales@example.com", "sales")
    viewer = api.member(owner, "viewer@example.com", "viewer")
    assert (
        api.client.delete(f"/v1/company/members/{viewer['user']['id']}", headers=Api.bearer(sales)).status_code == 403
    )
    assert _invite(api, viewer, "x@example.com").status_code == 403


def test_a_removed_member_loses_company_access_at_once_and_can_join_elsewhere(api: Api) -> None:
    owner = api.register("amina@example.com")
    mate = api.member(owner, "mate@example.com", "sales")
    api.client.delete(f"/v1/company/members/{mate['user']['id']}", headers=Api.bearer(owner))
    assert api.client.get("/v1/company", headers=Api.bearer(mate)).status_code == 403  # the old token is still valid
    other = api.register("b@example.com", company_name="Bravo Exports")
    _invite(api, other, "mate@example.com", "viewer")
    assert api.client.post("/v1/invitations/accept", json={"token": _token(api)}).status_code == 200


def test_another_companys_member_is_not_found(api: Api) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    b = api.register("b@example.com", company_name="Bravo Exports")
    victim = b["user"]["id"]
    assert api.client.delete(f"/v1/company/members/{victim}", headers=Api.bearer(a)).status_code == 404
    assert (
        api.client.patch(f"/v1/company/members/{victim}", json={"role": "viewer"}, headers=Api.bearer(a)).status_code
        == 404
    )
    assert len(api.client.get("/v1/company/members", headers=Api.bearer(b)).json()) == 1


def test_team_actions_are_audited(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    owner = api.register("amina@example.com")
    mate = api.member(owner, "mate@example.com", "sales")
    api.client.patch(f"/v1/company/members/{mate['user']['id']}", json={"role": "viewer"}, headers=Api.bearer(owner))
    api.client.delete(f"/v1/company/members/{mate['user']['id']}", headers=Api.bearer(owner))
    actions = {r["action"] for r in admin_conn_sync("SELECT action FROM app.audit_log")}
    assert {"auth.signup", "invitation.sent", "invitation.accepted", "member.role_changed", "member.removed"} <= actions


def test_accepting_for_an_address_that_already_has_a_login_elsewhere_is_a_conflict(api: Api) -> None:
    owner = api.register("amina@example.com")
    api.auth.users["ghost@example.com"] = type(next(iter(api.auth.users.values())))(
        "x", "ghost@example.com", "pw", True
    )
    _invite(api, owner, "ghost@example.com")
    body = {"token": _token(api), "full_name": "Ghost", "password": PASSWORD, "accepted_terms": True}
    response = api.client.post("/v1/invitations/accept", json=body)
    assert response.status_code == 409 and response.json()["error"]["code"] == "CONFLICT"


def test_accepting_during_a_supabase_outage_keeps_the_invitation(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "mate@example.com")
    body = {"token": _token(api), "full_name": "Mate", "password": PASSWORD, "accepted_terms": True}
    api.auth.down = True
    assert api.client.post("/v1/invitations/accept", json=body).status_code == 500
    api.auth.down = False
    assert api.client.post("/v1/invitations/accept", json=body).status_code == 200


def test_two_owners_cannot_remove_each_other_at_the_same_moment(api: Api, admin_conn_sync) -> None:  # type: ignore[no-untyped-def]
    from concurrent.futures import ThreadPoolExecutor

    first = api.register("amina@example.com")
    second = api.member(first, "mate@example.com", "admin")
    api.client.patch(f"/v1/company/members/{second['user']['id']}", json={"role": "owner"}, headers=Api.bearer(first))

    def remove(actor: dict[str, Any], victim: dict[str, Any]) -> int:
        response = api.client.delete(f"/v1/company/members/{victim['user']['id']}", headers=Api.bearer(actor))
        return int(response.status_code)

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda pair: remove(*pair), [(first, second), (second, first)]))
    owners = admin_conn_sync("SELECT count(*) AS n FROM app.company_members WHERE role = 'owner' AND status = 'active'")
    assert owners[0]["n"] >= 1  # never zero owners, whatever the order the two requests ran in
    assert codes.count(204) <= 1


def test_preview_shows_company_email_and_role_without_using_up_the_link(api: Api) -> None:
    owner = api.register("amina@example.com")
    _invite(api, owner, "new.person@example.com", "viewer")
    token = _token(api)
    first = api.client.get("/v1/invitations/preview", params={"token": token})
    assert first.status_code == 200
    assert first.json() == {
        "company_name": "Khan Traders",
        "email": "new.person@example.com",
        "role": "viewer",
        "account_exists": False,
    }
    assert api.client.get("/v1/invitations/preview", params={"token": token}).status_code == 200


def test_preview_of_a_bad_link_is_gone(api: Api) -> None:
    assert api.client.get("/v1/invitations/preview", params={"token": "x" * 40}).status_code == 410
    assert api.client.get("/v1/invitations/preview", params={"token": "short"}).status_code == 422

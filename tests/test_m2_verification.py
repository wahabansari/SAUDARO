"""Verification: the company side, the staff side, two reviewers, expiry rules and what the papers look like at rest."""

from typing import Any

import pytest

from tests.apihelpers import Api, build_api
from tests.m2 import Market, add_category, make_staff, pdf, png, sql

BASE = "/v1/store/verification"


@pytest.fixture
def m(api: Api) -> Market:
    add_category("rice", "Rice")
    return Market(api)


def staff_session(m: Market, email: str) -> dict[str, Any]:
    session = m.api.register(email, company_name=f"Staff Co {email}")
    make_staff(email)
    return session


def start(m: Market, session: dict[str, Any], level: int = 2) -> str:
    r = m.client.post(f"{BASE}/applications", json={"target_level": level}, headers=m.h(session))
    assert r.status_code == 201, r.text
    return str(r.json()["application"]["id"])


def upload(m: Market, session: dict[str, Any], app_id: str, kind: str, data: bytes | None = None) -> Any:
    return m.client.post(
        f"{BASE}/applications/{app_id}/documents",
        data={"kind": kind},
        files={"file": (f"{kind}.pdf", data or pdf(), "application/pdf")},
        headers=m.h(session),
    )


def add_certificate(m: Market, session: dict[str, Any]) -> str:
    r = m.client.post(
        "/v1/store/certificates",
        data={"type": "halal", "number": "H-1", "issuer": "PHA", "valid_from": "2026-01-01", "valid_to": "2028-01-01"},
        files={"file": ("h.png", png(), "image/png")},
        headers=m.h(session),
    )
    assert r.status_code == 201, r.text
    return str(r.json()[0]["id"])


def ready_application(m: Market, session: dict[str, Any], level: int = 2) -> str:
    """A manufacturer with every paper uploaded and the application submitted."""
    app_id = start(m, session, level)
    kinds = ["registration", "tax", "bank_letter"] + (["factory_audit"] if level == 3 else [])
    for n, kind in enumerate(kinds):
        assert upload(m, session, app_id, kind, pdf(n + 1)).status_code == 201
    add_certificate(m, session)
    done = m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(session))
    assert done.status_code == 200, done.text
    return app_id


@pytest.fixture
def seller(m: Market) -> dict[str, Any]:
    session = m.seller("a@example.com", registration_no="REG-2020-0042")
    m.client.patch("/v1/store", json={"business_type": "manufacturer"}, headers=m.h(session))
    return session


def accept_all(m: Market, staff: dict[str, Any], app_id: str) -> None:
    detail = m.client.get(f"/v1/staff/applications/{app_id}", headers=m.h(staff)).json()
    for paper in detail["papers"]:
        r = m.client.post(
            f"/v1/staff/applications/{app_id}/documents/{paper['id']}/decision",
            json={"decision": "accept"},
            headers=m.h(staff),
        )
        assert r.status_code == 200, r.text


def test_status_before_any_application(m: Market, seller: dict[str, Any]) -> None:
    body = m.client.get(BASE, headers=m.h(seller)).json()
    assert body["level"] == 1 and body["store_type"] == "manufacturer" and body["application"] is None


def test_one_open_application_and_no_asking_for_a_level_you_hold(m: Market, seller: dict[str, Any]) -> None:
    start(m, seller)
    again = m.client.post(f"{BASE}/applications", json={"target_level": 2}, headers=m.h(seller))
    assert again.status_code == 409 and again.json()["error"]["code"] == "APPLICATION_OPEN"
    held = m.client.post(f"{BASE}/applications", json={"target_level": 3}, headers=m.h(seller))
    assert held.status_code == 422  # Level 2 first
    assert m.client.post(f"{BASE}/applications", json={"target_level": 1}, headers=m.h(seller)).status_code == 422


def test_papers_are_checked_by_content_and_duplicates_refused(m: Market, seller: dict[str, Any]) -> None:
    app_id = start(m, seller)
    assert upload(m, seller, app_id, "registration", b"MZ not a pdf").status_code == 415
    assert upload(m, seller, app_id, "registration", pdf()).status_code == 201
    dup = upload(m, seller, app_id, "tax", pdf())
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "DUPLICATE_FILE"
    wrong = upload(m, seller, app_id, "warehouse_proof", pdf(2))
    assert wrong.status_code == 422  # not a paper for a manufacturer
    assert upload(m, seller, app_id, "passport", pdf(3)).status_code == 422
    assert upload(m, seller, "not-a-uuid", "tax", pdf(4)).status_code == 404


def test_papers_are_stored_encrypted_and_never_linked(m: Market, seller: dict[str, Any]) -> None:
    app_id = start(m, seller)
    plain = pdf(2)
    body = upload(m, seller, app_id, "registration", plain).json()
    stored = [v for (b, _), v in m.api.storage.files.items() if b == "kyc-docs"]
    assert len(stored) == 1 and stored[0] != plain and b"%PDF" not in stored[0]
    text = str(body).lower()
    assert "file_path" not in text and "url" not in text and "wrapped_key" not in text


def test_submit_needs_every_paper_and_then_locks(m: Market, seller: dict[str, Any]) -> None:
    app_id = start(m, seller)
    upload(m, seller, app_id, "registration")
    short = m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(seller))
    assert short.status_code == 422 and short.json()["error"]["code"] == "PAPERS_MISSING"
    assert set(short.json()["error"]["missing"]) == {"tax", "bank_letter", "certificate"}
    app_id = ready_application_after(m, seller, app_id)
    locked = upload(m, seller, app_id, "tax", pdf(9))
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "APPLICATION_LOCKED"
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(seller)).status_code == 409


def ready_application_after(m: Market, seller: dict[str, Any], app_id: str) -> str:
    upload(m, seller, app_id, "tax", pdf(2))
    upload(m, seller, app_id, "bank_letter", pdf(3))
    add_certificate(m, seller)
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(seller)).status_code == 200
    return app_id


def test_another_company_cannot_touch_my_application(m: Market, seller: dict[str, Any]) -> None:
    app_id = start(m, seller)
    other = m.seller("b@example.com", "Bravo Exports")
    r = upload(m, other, app_id, "registration")
    assert r.status_code == 404
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(other)).status_code == 404


def test_sales_role_cannot_manage_verification(m: Market, seller: dict[str, Any]) -> None:
    sales = m.api.member(seller, "sales@example.com", "sales")
    assert m.client.get(BASE, headers=m.h(sales)).status_code == 403


def test_importer_company_can_verify_with_its_own_paper_list(m: Market) -> None:
    importer = m.api.register("imp@example.com")
    body = m.client.get(BASE, headers=m.h(importer)).json()
    assert body["store_type"] == "importer"
    app_id = start(m, importer)
    assert upload(m, importer, app_id, "registration").status_code == 201
    assert upload(m, importer, app_id, "tax", pdf(2)).status_code == 201
    assert upload(m, importer, app_id, "bank_letter", pdf(3)).status_code == 422
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(importer)).status_code == 200


# ------------------------------------------------------------------ staff
def test_staff_routes_refuse_ordinary_users_and_unknown_hosts(m: Market, seller: dict[str, Any]) -> None:
    assert m.client.get("/v1/staff/applications", headers=m.h(seller)).status_code == 403
    assert m.client.get("/v1/staff/applications").status_code == 401
    staff = staff_session(m, "staff@example.com")
    assert m.client.get("/v1/staff/applications", headers=m.h(staff)).status_code == 200
    sql("UPDATE app.profiles SET is_staff = false WHERE email = 'staff@example.com'")
    assert (
        m.client.get("/v1/staff/applications", headers=m.h(staff)).status_code == 403
    )  # read from the database each time


def test_staff_host_is_enforced(clean_db: None) -> None:
    with build_api(staff_host="staff.internal.test") as api:
        mm = Market(api)
        staff = staff_session(mm, "staff@example.com")
        assert mm.client.get("/v1/staff/applications", headers=mm.h(staff)).status_code == 404
        ok = mm.client.get("/v1/staff/applications", headers={**mm.h(staff), "host": "staff.internal.test"})
        assert ok.status_code == 200


def test_full_level_two_approval(m: Market, seller: dict[str, Any]) -> None:
    m.publish_store(seller)
    live = m.live_product(seller)
    app_id = ready_application(m, seller)
    staff = staff_session(m, "staff@example.com")
    queue = m.client.get("/v1/staff/applications", headers=m.h(staff)).json()["items"]
    assert [q["id"] for q in queue] == [app_id]
    detail = m.client.get(f"/v1/staff/applications/{app_id}", headers=m.h(staff)).json()
    assert detail["company"]["registration_no"] == "REG-2020-0042" and len(detail["papers"]) == 3
    early = m.client.post(
        f"/v1/staff/applications/{app_id}/decision", json={"decision": "approve", "note": "ok"}, headers=m.h(staff)
    )
    assert early.status_code == 409 and early.json()["error"]["code"] == "PAPERS_PENDING"
    # opening a paper writes an audit row, and the link serves the original bytes
    paper = detail["papers"][0]
    link = m.client.post(f"/v1/staff/applications/{app_id}/documents/{paper['id']}/link", headers=m.h(staff)).json()
    served = m.client.get(link["url"], headers=m.h(staff))
    assert (
        served.status_code == 200
        and served.content.startswith(b"%PDF")
        and served.headers["cache-control"] == "no-store"
    )
    assert m.client.get(link["url"], headers=m.h(seller)).status_code == 403  # another user cannot use the link
    assert sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'verification.paper_opened'")[0]["n"] == 1
    accept_all(m, staff, app_id)
    approved = m.client.post(
        f"/v1/staff/applications/{app_id}/decision",
        json={"decision": "approve", "note": "All good"},
        headers=m.h(staff),
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved" and approved.json()["level"] == 2
    mine = m.client.get(BASE, headers=m.h(seller)).json()
    assert mine["level"] == 2 and mine["verified_until"] is not None
    assert m.client.get("/v1/stores/karachi-rice-mills").json()["level"] == 2
    verified = m.client.get("/v1/products", params={"verified": "true"}).json()["items"]
    assert [i["id"] for i in verified] == [live["id"]]
    events = sql(
        "SELECT e.level_from, e.level_to FROM app.verification_events e JOIN app.companies c ON c.id = e.company_id"
        " WHERE c.legal_name = 'Karachi Rice Mills' ORDER BY e.created_at"
    )
    assert [(e["level_from"], e["level_to"]) for e in events] == [(0, 1), (1, 2)]
    assert sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'verification.level_changed'")[0]["n"] == 1
    again = m.client.post(
        f"/v1/staff/applications/{app_id}/decision", json={"decision": "approve", "note": "x"}, headers=m.h(staff)
    )
    assert again.status_code == 409 and again.json()["error"]["code"] == "APPLICATION_LOCKED"
    held = m.client.post(f"{BASE}/applications", json={"target_level": 2}, headers=m.h(seller))
    assert held.status_code == 409 and held.json()["error"]["code"] == "LEVEL_ALREADY_HELD"


def test_rejected_paper_sends_the_application_back_for_changes(m: Market, seller: dict[str, Any]) -> None:
    app_id = ready_application(m, seller)
    staff = staff_session(m, "staff@example.com")
    detail = m.client.get(f"/v1/staff/applications/{app_id}", headers=m.h(staff)).json()
    paper = detail["papers"][0]
    url = f"/v1/staff/applications/{app_id}/documents/{paper['id']}/decision"
    assert m.client.post(url, json={"decision": "reject"}, headers=m.h(staff)).status_code == 422  # a reason is needed
    assert (
        m.client.post(url, json={"decision": "reject", "reason_code": "unreadable"}, headers=m.h(staff)).status_code
        == 200
    )
    back = m.client.post(
        f"/v1/staff/applications/{app_id}/decision",
        json={"decision": "needs_changes", "note": "Send a clearer scan"},
        headers=m.h(staff),
    )
    assert back.json()["status"] == "needs_changes"
    mine = m.client.get(BASE, headers=m.h(seller)).json()["application"]
    assert (
        mine["status"] == "needs_changes"
        and mine["decision_note"] == "Send a clearer scan"
        and mine["missing"] == [paper["kind"]]
    )
    fresh = upload(m, seller, app_id, paper["kind"], pdf(7))
    assert fresh.status_code == 201
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(seller)).status_code == 200


def test_level_three_needs_two_different_reviewers(m: Market, seller: dict[str, Any]) -> None:
    first_app = ready_application(m, seller)
    one = staff_session(m, "one@example.com")
    two = staff_session(m, "two@example.com")
    accept_all(m, one, first_app)
    m.client.post(
        f"/v1/staff/applications/{first_app}/decision", json={"decision": "approve", "note": "L2"}, headers=m.h(one)
    )
    app_id = start(m, seller, 3)
    for n, kind in enumerate(["registration", "tax", "bank_letter", "factory_audit"]):
        assert upload(m, seller, app_id, kind, pdf(10 + n)).status_code == 201
    assert m.client.post(f"{BASE}/applications/{app_id}/submit", headers=m.h(seller)).status_code == 200
    accept_all(m, one, app_id)
    decision = {"decision": "approve", "note": "Visited the site"}
    first = m.client.post(f"/v1/staff/applications/{app_id}/decision", json=decision, headers=m.h(one))
    assert first.status_code == 200 and first.json()["status"] == "awaiting_second_reviewer"
    assert m.client.get(BASE, headers=m.h(seller)).json()["level"] == 2
    same = m.client.post(f"/v1/staff/applications/{app_id}/decision", json=decision, headers=m.h(one))
    assert same.status_code == 409 and same.json()["error"]["code"] == "SECOND_REVIEWER_REQUIRED"
    final = m.client.post(f"/v1/staff/applications/{app_id}/decision", json=decision, headers=m.h(two))
    assert final.json()["status"] == "approved" and final.json()["level"] == 3


def test_same_registration_number_cannot_be_verified_twice(m: Market, seller: dict[str, Any]) -> None:
    app_id = ready_application(m, seller)
    staff = staff_session(m, "staff@example.com")
    accept_all(m, staff, app_id)
    assert (
        m.client.post(
            f"/v1/staff/applications/{app_id}/decision", json={"decision": "approve", "note": "ok"}, headers=m.h(staff)
        ).status_code
        == 200
    )
    twin = m.seller("twin@example.com", "Twin Mills", registration_no="reg 2020/0042")
    m.client.patch("/v1/store", json={"business_type": "manufacturer"}, headers=m.h(twin))
    twin_app = ready_application(m, twin)
    accept_all(m, staff, twin_app)
    blocked = m.client.post(
        f"/v1/staff/applications/{twin_app}/decision", json={"decision": "approve", "note": "ok"}, headers=m.h(staff)
    )
    assert blocked.status_code == 409
    assert m.client.get(BASE, headers=m.h(twin)).json()["level"] == 1  # nothing changed


def test_certificate_review_makes_the_badge_real(m: Market, seller: dict[str, Any]) -> None:
    m.publish_store(seller)
    item = m.live_product(seller, certification_codes=["halal"])
    cert_id = add_certificate(m, seller)
    url = "/v1/products/karachi-rice-mills/super-kernel-basmati-rice"
    assert m.client.get(url).json()["certifications"] == [{"code": "halal", "name": "Halal", "verified": False}]
    assert m.client.get("/v1/products", params={"cert": "halal"}).json()["items"] == []  # claimed, not checked
    staff = staff_session(m, "staff@example.com")
    pending = m.client.get("/v1/staff/certificates", headers=m.h(staff)).json()["items"]
    assert [p["id"] for p in pending] == [cert_id]
    assert m.client.get(f"/v1/staff/certificates/{cert_id}/link", headers=m.h(staff)).status_code == 200
    ok = m.client.post(f"/v1/staff/certificates/{cert_id}/decision", json={"decision": "accept"}, headers=m.h(staff))
    assert ok.json()["status"] == "checked"
    assert m.client.get(url).json()["certifications"][0]["verified"] is True
    assert [i["id"] for i in m.client.get("/v1/products", params={"cert": "halal"}).json()["items"]] == [item["id"]]


def test_takedowns_hide_things_and_are_audited(m: Market, seller: dict[str, Any]) -> None:
    m.publish_store(seller)
    item = m.live_product(seller)
    staff = staff_session(m, "staff@example.com")
    reason = {"reason": "Counterfeit goods"}
    assert (
        m.client.post(f"/v1/staff/products/{item['id']}/takedown", json=reason, headers=m.h(seller)).status_code == 403
    )
    assert (
        m.client.post(f"/v1/staff/products/{item['id']}/takedown", json=reason, headers=m.h(staff)).status_code == 200
    )
    assert m.client.get("/v1/products").json()["items"] == []
    assert (
        m.client.post("/v1/staff/stores/karachi-rice-mills/suspend", json=reason, headers=m.h(staff)).status_code == 200
    )
    assert m.client.get("/v1/stores/karachi-rice-mills").status_code == 404
    assert (
        m.client.post("/v1/staff/stores/karachi-rice-mills/restore", json=reason, headers=m.h(staff)).status_code == 200
    )
    assert m.client.get("/v1/stores/karachi-rice-mills").status_code == 200
    actions = {r["action"] for r in sql("SELECT action FROM app.audit_log")}
    assert {"product.takedown", "store.suspended"} <= actions
    assert (
        m.client.post(f"/v1/staff/products/{item['id']}/takedown", json={"reason": ""}, headers=m.h(staff)).status_code
        == 422
    )


def test_reports_are_resolved_by_staff(m: Market, seller: dict[str, Any]) -> None:
    m.publish_store(seller)
    item = m.live_product(seller)
    buyer = m.api.register("buyer@example.com", company_name="Dubai Foods", country="AE")
    m.client.post(
        "/v1/reports", json={"target_type": "product", "target_id": item["id"], "reason": "spam"}, headers=m.h(buyer)
    )
    staff = staff_session(m, "staff@example.com")
    reports = m.client.get("/v1/staff/reports", headers=m.h(staff)).json()["items"]
    assert len(reports) == 1
    done = m.client.post(
        f"/v1/staff/reports/{reports[0]['id']}/resolve",
        json={"action": "dismissed", "note": "Fine"},
        headers=m.h(staff),
    )
    assert done.json()["status"] == "dismissed"
    assert m.client.get("/v1/staff/reports", headers=m.h(staff)).json()["items"] == []


def test_a_company_can_withdraw_and_then_apply_again(m: Market, seller: dict[str, Any]) -> None:
    app_id = start(m, seller)
    done = m.client.post(f"{BASE}/applications/{app_id}/withdraw", headers=m.h(seller))
    assert done.status_code == 200
    assert m.client.get(BASE, headers=m.h(seller)).json()["application"]["status"] == "withdrawn"
    assert m.client.post(f"{BASE}/applications/{app_id}/withdraw", headers=m.h(seller)).status_code == 409
    assert m.client.post(f"{BASE}/applications/{uuid_text()}/withdraw", headers=m.h(seller)).status_code == 404
    assert m.client.post(f"{BASE}/applications", json={"target_level": 2}, headers=m.h(seller)).status_code == 201


def uuid_text() -> str:
    import uuid

    return str(uuid.uuid4())

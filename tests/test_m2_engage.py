"""Saving, comparing, reporting, counting views and opening documents."""

from typing import Any

import pytest

from saudaro_api import ratelimit
from saudaro_api.routers import engage
from tests.apihelpers import Api
from tests.m2 import Market, add_category, png, sql

BOT = {"user-agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"}


@pytest.fixture
def m(api: Api) -> Market:
    add_category("rice", "Rice")
    return Market(api)


@pytest.fixture
def shop(m: Market) -> dict[str, Any]:
    seller = m.seller("a@example.com")
    m.publish_store(seller)
    product = m.live_product(seller)
    other = m.seller("b@example.com", "Bravo Exports")
    m.publish_store(other)
    buyer = m.api.register("buyer@example.com", company_name="Dubai Foods", country="AE")
    return {"seller": seller, "product": product, "other": other, "buyer": buyer}


def test_save_and_unsave_a_store_is_repeatable_and_private(m: Market, shop: dict[str, Any]) -> None:
    buyer, other = m.h(shop["buyer"]), m.h(shop["other"])
    for _ in range(2):  # saving twice is fine
        assert m.client.put("/v1/me/saved/stores/karachi-rice-mills", headers=buyer).status_code == 204
    saved = m.client.get("/v1/me/saved/stores", headers=buyer).json()["items"]
    assert [s["slug"] for s in saved] == ["karachi-rice-mills"]
    assert m.client.get("/v1/me/saved/stores", headers=other).json()["items"] == []  # my list is mine only
    assert m.client.put("/v1/me/saved/stores/no-such", headers=buyer).status_code == 404
    assert m.client.delete("/v1/me/saved/stores/karachi-rice-mills", headers=buyer).status_code == 204
    assert m.client.get("/v1/me/saved/stores", headers=buyer).json()["items"] == []


def test_save_a_product_and_the_save_limit(m: Market, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    buyer = m.h(shop["buyer"])
    pid = shop["product"]["id"]
    assert m.client.put(f"/v1/me/saved/products/{pid}", headers=buyer).status_code == 204
    assert [i["id"] for i in m.client.get("/v1/me/saved/products", headers=buyer).json()["items"]] == [pid]
    second = m.live_product(shop["seller"], "Second Rice")
    monkeypatch.setattr(engage, "SAVE_LIMIT", 1)
    full = m.client.put(f"/v1/me/saved/products/{second['id']}", headers=buyer)
    assert full.status_code == 409 and full.json()["error"]["code"] == "SAVE_LIMIT_REACHED"
    assert m.client.put(f"/v1/me/saved/products/{pid}", headers=buyer).status_code == 204  # already saved: no error
    assert m.client.put("/v1/me/saved/products/not-a-uuid", headers=buyer).status_code == 404
    assert m.client.put("/v1/me/saved/products", headers=buyer).status_code == 405


def test_a_draft_product_cannot_be_saved(m: Market, shop: dict[str, Any]) -> None:
    draft = m.product(shop["seller"], "Draft Rice")
    assert m.client.put(f"/v1/me/saved/products/{draft['id']}", headers=m.h(shop["buyer"])).status_code == 404


def test_compare_replaces_the_list_and_stops_at_four(m: Market, shop: dict[str, Any]) -> None:
    buyer = m.h(shop["buyer"])
    both = m.client.put(
        "/v1/me/compare",
        json={"store_ids": ["karachi-rice-mills", "bravo-exports", "karachi-rice-mills", "ghost"]},
        headers=buyer,
    )
    assert [s["slug"] for s in both.json()["stores"]] == ["karachi-rice-mills", "bravo-exports"]
    assert [s["slug"] for s in m.client.get("/v1/me/compare", headers=buyer).json()["stores"]] == [
        "karachi-rice-mills",
        "bravo-exports",
    ]
    five = m.client.put("/v1/me/compare", json={"store_ids": [f"s{n}" for n in range(5)]}, headers=buyer)
    assert five.status_code == 422 and five.json()["error"]["code"] == "COMPARE_LIMIT"
    assert m.client.delete("/v1/me/compare", headers=buyer).status_code == 204
    assert m.client.get("/v1/me/compare", headers=buyer).json() == {"stores": []}
    assert m.client.put("/v1/me/compare", json={"store_ids": [], "extra": 1}, headers=buyer).status_code == 422


def test_report_once_and_not_again(m: Market, shop: dict[str, Any]) -> None:
    buyer = m.h(shop["buyer"])
    body = {"target_type": "product", "target_id": shop["product"]["id"], "reason": "fake", "note": "<b>looks</b> fake"}
    assert m.client.post("/v1/reports", json=body, headers=buyer).status_code == 201
    again = m.client.post("/v1/reports", json=body, headers=buyer)
    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_REPORTED"
    assert sql("SELECT note FROM app.reports")[0]["note"] == "looks fake"
    ghost = m.client.post(
        "/v1/reports", json={**body, "target_id": "11111111-1111-1111-1111-111111111111"}, headers=buyer
    )
    assert ghost.status_code == 404
    for bad in ({**body, "reason": "rude"}, {**body, "target_type": "user"}, {**body, "target_id": "x"}):
        assert m.client.post("/v1/reports", json=bad, headers=buyer).status_code == 422
    assert m.client.post("/v1/reports", json=body).status_code == 401


def test_report_daily_limit(m: Market, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratelimit, "REPORTS_PER_USER", ratelimit.Limit("reports_user", 1, 86400))
    buyer = m.h(shop["buyer"])
    first = {
        "target_type": "store",
        "target_id": str(sql("SELECT company_id FROM app.store_profiles LIMIT 1")[0]["company_id"]),
        "reason": "spam",
    }
    assert m.client.post("/v1/reports", json=first, headers=buyer).status_code == 201
    second = m.client.post("/v1/reports", json={**first, "reason": "fake"}, headers=buyer)
    assert second.status_code == 429


def test_views_count_once_per_reader_per_day_and_not_for_crawlers(m: Market, shop: dict[str, Any]) -> None:
    url = "/v1/products/karachi-rice-mills/super-kernel-basmati-rice/view"
    assert m.client.post(url).status_code == 204
    assert m.client.post(url).status_code == 204  # same guest again: ignored
    assert m.client.post(url, headers=BOT).status_code == 204
    assert m.client.post(url, headers=m.h(shop["buyer"])).status_code == 204
    assert sql("SELECT view_count FROM app.products WHERE slug = 'super-kernel-basmati-rice'")[0]["view_count"] == 2
    stats = m.client.get("/v1/store/stats", headers=m.h(shop["seller"])).json()
    assert stats["totals"]["views"] == 2
    assert m.client.post("/v1/products/karachi-rice-mills/nope/view").status_code == 404


def _document(m: Market, shop: dict[str, Any], access: str) -> str:
    pid = shop["product"]["id"]
    r = m.client.post(
        f"/v1/store/products/{pid}/documents",
        data={"kind": "lab_report", "access": access},
        files={"file": ("lab.png", png(), "image/png")},
        headers=m.h(shop["seller"]),
    )
    assert r.status_code == 201, r.text
    return str(r.json()["documents"][-1]["id"])


def test_document_links_follow_the_access_rule_and_are_audited(m: Market, shop: dict[str, Any]) -> None:
    public_doc = _document(m, shop, "public")
    private_doc = _document(m, shop, "verified_importers")
    base = "/v1/products/karachi-rice-mills/super-kernel-basmati-rice/documents"
    assert m.client.post(f"{base}/{public_doc}/link").status_code == 401  # guests open nothing
    ok = m.client.post(f"{base}/{private_doc}/link", headers=m.h(shop["buyer"]))
    assert ok.status_code == 200 and ok.json()["expires_in"] == 60 and "expires=60" in ok.json()["url"]
    assert sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'document.link_created'")[0]["n"] == 1
    # an importer whose company has no level yet cannot open a verified-importers paper, but can open a public one
    sql("UPDATE app.companies SET verification_level = 0 WHERE legal_name = 'Dubai Foods'")
    restricted = m.client.post(f"{base}/{private_doc}/link", headers=m.h(shop["buyer"]))
    assert restricted.status_code == 403 and restricted.json()["error"]["code"] == "DOCUMENT_RESTRICTED"
    assert m.client.post(f"{base}/{public_doc}/link", headers=m.h(shop["buyer"])).status_code == 200
    # a paper of another product answers 404
    assert (
        m.client.post(f"{base}/11111111-1111-1111-1111-111111111111/link", headers=m.h(shop["buyer"])).status_code
        == 404
    )
    m.api.storage.down = True
    assert m.client.post(f"{base}/{public_doc}/link", headers=m.h(shop["buyer"])).status_code == 503


def test_document_link_limit(m: Market, shop: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _document(m, shop, "public")
    monkeypatch.setattr(ratelimit, "DOCUMENT_LINK_PER_USER", ratelimit.Limit("doc_link_user", 2, 3600))
    url = f"/v1/products/karachi-rice-mills/super-kernel-basmati-rice/documents/{doc}/link"
    codes = [m.client.post(url, headers=m.h(shop["buyer"])).status_code for _ in range(3)]
    assert codes == [200, 200, 429]

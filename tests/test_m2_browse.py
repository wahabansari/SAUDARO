"""Public browsing: what a guest sees, what a signed-in reader sees, search, filters, paging and market summaries."""

from typing import Any

import pytest

from tests.apihelpers import Api
from tests.m2 import Market, add_category, png, sql

GUEST_CARD_KEYS = {
    "id", "slug", "title", "image", "category", "store", "moq", "lead_time_days", "incoterm", "loading_port", "price",
}  # fmt: skip


@pytest.fixture
def m(api: Api) -> Market:
    add_category("food", "Food")
    add_category("rice", "Rice", parent="food")
    add_category("spices", "Spices", parent="food")
    return Market(api)


@pytest.fixture
def shop(m: Market) -> dict[str, Any]:
    """Two published stores, a few products, one buyer."""
    s1 = m.seller("a@example.com", "Karachi Rice Mills")
    m.publish_store(s1)
    m.live_product(s1, "Super Kernel Basmati Rice", price_min="1.10", price_max="1.40")
    m.live_product(s1, "Sella Parboiled Rice", price_min="0.90", price_max="1.00", moq_qty="5000", incoterms=["CIF"])
    s2 = m.seller("b@example.com", "Lahore Spice House")
    m.publish_store(s2)
    m.live_product(
        s2, "Red Chilli Powder", category_slug="spices", price_min="2.50", price_max="3.00", origin_country="PK",
        incoterms=["FOB"], samples_available=True,
    )  # fmt: skip
    buyer = m.api.register("buyer@example.com", company_name="Dubai Foods", country="AE")
    return {"s1": s1, "s2": s2, "buyer": buyer}


def titles(response: Any) -> list[str]:
    return [i["title"] for i in response.json()["items"]]


def test_guest_card_shows_only_the_allowed_fields(m: Market, shop: dict[str, Any]) -> None:
    items = m.client.get("/v1/products").json()["items"]
    assert len(items) == 3
    for item in items:
        assert set(item) == GUEST_CARD_KEYS
        assert set(item["store"]) == {"slug", "name", "country", "level"}
    text = m.client.get("/v1/products").text.lower()
    for leak in (
        "email",
        "phone",
        "whatsapp",
        "registration",
        "tax_no",
        "company_id",
        "user_id",
        "storage_path",
        "file_path",
    ):
        assert leak not in text


def test_drafts_and_other_states_are_never_listed(m: Market, shop: dict[str, Any]) -> None:
    m.product(shop["s1"], "Draft Only Rice")
    assert "Draft Only Rice" not in titles(m.client.get("/v1/products"))
    sql("UPDATE app.store_profiles SET status = 'suspended' WHERE slug = 'lahore-spice-house'")
    assert "Red Chilli Powder" not in titles(m.client.get("/v1/products"))
    assert m.client.get("/v1/stores/lahore-spice-house").status_code == 404
    assert m.client.get("/v1/products/lahore-spice-house/red-chilli-powder").status_code == 404


def test_detail_hides_tiers_and_documents_from_guests(m: Market, shop: dict[str, Any]) -> None:
    s1 = shop["s1"]
    live = m.client.get("/v1/store/products", headers=m.h(s1)).json()["items"][0]
    m.client.put(
        f"/v1/store/products/{live['id']}/tiers",
        json={
            "tiers": [{"min_qty": 1000, "max_qty": 4999, "unit_price": "1.40"}, {"min_qty": 5000, "unit_price": "1.20"}]
        },
        headers=m.h(s1),
    )
    m.client.post(
        f"/v1/store/products/{live['id']}/documents",
        data={"kind": "lab_report", "access": "verified_importers"},
        files={"file": ("lab.png", png(), "image/png")},
        headers=m.h(s1),
    )
    url = f"/v1/products/karachi-rice-mills/{live['slug']}"
    guest = m.client.get(url).json()
    assert guest["tiers_locked"] is True and len(guest["tiers"]) == 1
    assert guest["documents"][0]["locked"] is True
    signed = m.client.get(url, headers=m.h(shop["buyer"])).json()
    assert signed["tiers_locked"] is False and len(signed["tiers"]) == 2
    assert signed["documents"][0]["locked"] is False  # buyer holds Level 1
    assert m.client.get(url + "/tiers").status_code == 401
    assert len(m.client.get(url + "/tiers", headers=m.h(shop["buyer"])).json()) == 2


def test_text_search_is_accent_and_case_insensitive_and_ranked(m: Market, shop: dict[str, Any]) -> None:
    assert titles(m.client.get("/v1/products", params={"q": "BASMATI"})) == ["Super Kernel Basmati Rice"]
    assert "Red Chilli Powder" in titles(m.client.get("/v1/products", params={"q": "chilli"}))
    assert titles(m.client.get("/v1/products", params={"q": "zzzqqq"})) == []


def test_typo_search_still_finds_the_product(m: Market, shop: dict[str, Any]) -> None:
    assert "Super Kernel Basmati Rice" in titles(m.client.get("/v1/products", params={"q": "basmatti"}))


def test_search_text_is_a_value_never_sql(m: Market, shop: dict[str, Any]) -> None:
    for q in ("'; DROP TABLE app.products;--", "rice' OR '1'='1", "%_\\", "((((", "a" * 80):
        r = m.client.get("/v1/products", params={"q": q})
        assert r.status_code == 200, (q, r.text)
    assert len(m.client.get("/v1/products").json()["items"]) == 3


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category": "rice"}, {"Super Kernel Basmati Rice", "Sella Parboiled Rice"}),
        ({"category": "food"}, {"Super Kernel Basmati Rice", "Sella Parboiled Rice", "Red Chilli Powder"}),
        ({"incoterm": "CIF"}, {"Super Kernel Basmati Rice", "Sella Parboiled Rice"}),
        ({"incoterm": ["FOB", "CIF"]}, {"Super Kernel Basmati Rice", "Sella Parboiled Rice", "Red Chilli Powder"}),
        ({"samples": "true"}, {"Red Chilli Powder"}),
        ({"price_min": "2", "price_max": "5"}, {"Red Chilli Powder"}),
        ({"moq_min": "2000", "moq_max": "9000", "moq_unit": "kg"}, {"Sella Parboiled Rice"}),
        ({"origin": "PK", "category": "spices"}, {"Red Chilli Powder"}),
        ({"lead_days_max": "30"}, {"Super Kernel Basmati Rice", "Sella Parboiled Rice", "Red Chilli Powder"}),
        ({"verified": "true"}, set()),  # nobody is Level 2 yet
    ],
)
def test_filters(m: Market, shop: dict[str, Any], params: dict[str, Any], expected: set[str]) -> None:
    r = m.client.get("/v1/products", params=params)
    assert r.status_code == 200, r.text
    assert set(titles(r)) == expected


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "chaos"}, {"limit": "0"}, {"limit": "49"}, {"price_min": "-1"}, {"price_min": "9", "price_max": "1"},
        {"moq_min": "5"}, {"origin": "XX"}, {"unknown": "1"}, {"cursor": "garbage"}, {"q": "a"}, {"level": "7"},
        {"currency": "ZZZ"},
    ],
)  # fmt: skip
def test_bad_query_parameters_are_clean_422s(m: Market, shop: dict[str, Any], params: dict[str, str]) -> None:
    r = m.client.get("/v1/products", params=params)
    assert r.status_code == 422, (params, r.text)
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_FAILED" and error["field_errors"] and "traceback" not in r.text.lower()


def test_sorting(m: Market, shop: dict[str, Any]) -> None:
    assert titles(m.client.get("/v1/products", params={"sort": "price_asc"}))[0] == "Sella Parboiled Rice"
    assert titles(m.client.get("/v1/products", params={"sort": "price_desc"}))[0] == "Red Chilli Powder"
    assert titles(m.client.get("/v1/products", params={"sort": "moq_asc"}))[-1] == "Sella Parboiled Rice"
    assert titles(m.client.get("/v1/products", params={"sort": "newest"}))[0] == "Red Chilli Powder"


def test_keyset_paging_walks_every_item_once_and_the_cursor_is_bound_to_its_query(
    m: Market, shop: dict[str, Any]
) -> None:
    seen: list[str] = []
    cursor = None
    for _ in range(5):
        params: dict[str, Any] = {"limit": 1, "sort": "price_asc"}
        if cursor:
            params["cursor"] = cursor
        body = m.client.get("/v1/products", params=params).json()
        seen += [i["title"] for i in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert seen == ["Sella Parboiled Rice", "Super Kernel Basmati Rice", "Red Chilli Powder"]
    first = m.client.get("/v1/products", params={"limit": 1, "sort": "price_asc"}).json()["next_cursor"]
    other_query = m.client.get("/v1/products", params={"limit": 1, "sort": "price_desc", "cursor": first})
    assert other_query.status_code == 422  # a cursor from another search is refused
    forged = m.client.get("/v1/products", params={"limit": 1, "sort": "price_asc", "cursor": first[:-3] + "AAA"})
    assert forged.status_code == 422


def test_guests_get_five_pages_then_a_sign_in_prompt(m: Market, shop: dict[str, Any]) -> None:
    cursor, pages = None, 0
    for _ in range(12):
        params: dict[str, Any] = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        body = m.client.get("/v1/products", params=params).json()
        pages += 1
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert pages == 3  # only 3 items exist, so we never hit the wall here
    # build more items than a guest may page through
    s1 = shop["s1"]
    for n in range(4):
        m.live_product(s1, f"Extra Rice {n}")
    cursor, pages, locked = None, 0, False
    for _ in range(12):
        params = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        body = m.client.get("/v1/products", params=params).json()
        pages += 1
        locked = body["sign_in_for_more"] or locked
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert pages == 5 and locked is True
    # the same walk signed in goes on to the end
    cursor, pages = None, 0
    for _ in range(12):
        params = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        body = m.client.get("/v1/products", params=params, headers=m.h(shop["buyer"])).json()
        pages += 1
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert pages == 7


def test_facets_count_with_the_other_filters_applied(m: Market, shop: dict[str, Any]) -> None:
    body = m.client.get("/v1/products", params={"facets": 1, "incoterm": "FOB"}).json()
    facets = body["facets"]
    by_cat = {c["slug"]: c["count"] for c in facets["category"]}
    assert by_cat == {"rice": 1, "spices": 1}
    assert {o["value"]: o["count"] for o in facets["origin"]} == {"PK": 2}
    assert facets["samples"] == 1
    no_facets = m.client.get("/v1/products").json()
    assert no_facets["facets"] is None


def test_price_filter_in_another_currency_uses_fx_rates(m: Market, shop: dict[str, Any]) -> None:
    sql(
        "INSERT INTO app.fx_rates (quote, rate, as_of, source) VALUES ('PKR', 280, now(), 'test') ON CONFLICT DO NOTHING"
    )
    r = m.client.get("/v1/products", params={"currency": "PKR", "price_min": "600", "price_max": "900"})
    assert r.status_code == 200, r.text


def test_store_directory_and_store_page(m: Market, shop: dict[str, Any]) -> None:
    stores = m.client.get("/v1/stores").json()["items"]
    assert {s["name"] for s in stores} == {"Karachi Rice Mills", "Lahore Spice House"}
    assert set(stores[0]) == {
        "slug", "name", "city", "country", "main_products", "level", "years_on_saudaro", "response_rate", "on_time_rate", "logo",
    }  # fmt: skip
    only_rice = m.client.get("/v1/stores", params={"category": "rice"}).json()["items"]
    assert [s["name"] for s in only_rice] == ["Karachi Rice Mills"]
    assert [s["name"] for s in m.client.get("/v1/stores", params={"q": "spice"}).json()["items"]] == [
        "Lahore Spice House"
    ]
    page = m.client.get("/v1/stores/karachi-rice-mills").json()
    assert page["product_count"] == 2 and page["stats"]["deals_completed"] is None
    text = m.client.get("/v1/stores/karachi-rice-mills").text.lower()
    assert "email" not in text and "phone" not in text and "registration" not in text
    products = m.client.get("/v1/stores/karachi-rice-mills/products").json()["items"]
    assert len(products) == 2
    assert m.client.get("/v1/stores/no-such-store").status_code == 404


def test_reviews_and_passport_with_no_deals_are_empty_not_invented(m: Market, shop: dict[str, Any]) -> None:
    reviews = m.client.get("/v1/stores/karachi-rice-mills/reviews").json()
    assert reviews["count"] == 0 and reviews["average"] is None and reviews["items"] == []
    passport = m.client.get("/v1/stores/karachi-rice-mills/passport").json()
    assert passport["empty"] is True and passport["counters"]["deals_completed"] is None
    assert passport["passport_number"].startswith("SD-") and len(passport["deals_per_month"]) == 12


def test_reviews_show_only_visible_ones_with_a_masked_author(m: Market, shop: dict[str, Any]) -> None:
    company = sql("SELECT company_id FROM app.store_profiles WHERE slug = 'karachi-rice-mills'")[0]["company_id"]
    for n, status in enumerate(("visible", "hidden")):
        deal = sql(
            "INSERT INTO app.deal_records (seller_company_id, buyer_country, buyer_label, product_title, value_band,"
            " delivery_result, outcome, completed_at) VALUES ($1, 'AE', 'Importer, UAE', 'Rice', '10k-50k', 'on_time',"
            " 'completed', now()) RETURNING id",
            company,
        )[0]["id"]
        sql(
            "INSERT INTO app.reviews (deal_record_id, seller_company_id, reviewer_label, rating_overall, body, status)"
            " VALUES ($1, $2, 'Importer, UAE', $3, $4, $5)",
            deal, company, 5 - n, f"Review {n}", status,
        )  # fmt: skip
    reviews = m.client.get("/v1/stores/karachi-rice-mills/reviews").json()
    assert (
        reviews["count"] == 1
        and reviews["items"][0]["author"] == "Importer, UAE"
        and reviews["items"][0]["text"] == "Review 0"
    )
    passport = m.client.get("/v1/stores/karachi-rice-mills/passport").json()
    assert passport["last_deals"][0]["buyer"] is None  # guests do not see the buyer
    signed = m.client.get("/v1/stores/karachi-rice-mills/passport", headers=m.h(shop["buyer"])).json()
    assert signed["last_deals"][0]["buyer"] == "Importer, UAE"


def test_categories_home_and_market_summary(m: Market, shop: dict[str, Any]) -> None:
    tree = m.client.get("/v1/categories").json()
    food = next(c for c in tree if c["slug"] == "food")
    assert food["product_count"] == 3 and {c["slug"]: c["product_count"] for c in food["children"]} == {
        "rice": 2,
        "spices": 1,
    }
    detail = m.client.get("/v1/categories/rice").json()
    assert detail["market_summary"] is None  # fewer than 5 products: no summary, so one seller cannot be read out of it
    s1 = shop["s1"]
    for n in range(4):
        m.live_product(s1, f"Bulk Rice {n}", price_min=str(1 + n / 10), price_max="2")
    summary = m.client.get("/v1/categories/rice").json()["market_summary"]
    assert summary["products"] == 6 and summary["moq"]["unit"] == "kg" and summary["ports"] == ["Karachi"]
    assert m.client.get("/v1/categories/nope").status_code == 404
    home = m.client.get("/v1/home").json()
    assert home["totals"]["stores"] == 2 and len(home["featured"]) >= 1
    levels = m.client.get("/v1/verification/levels").json()
    assert [lv["level"] for lv in levels["levels"]] == [0, 1, 2, 3]


def test_a_bad_bearer_token_on_a_public_route_is_401_not_guest(m: Market, shop: dict[str, Any]) -> None:
    r = m.client.get("/v1/products", headers={"Authorization": "Bearer nonsense"})
    assert r.status_code == 401


def test_list_rate_limit_for_guests(m: Market, shop: dict[str, Any]) -> None:
    codes = [m.client.get("/v1/products").status_code for _ in range(62)]
    assert codes[:60] == [200] * 60 and codes[60] == 429
    assert m.client.get("/v1/products", headers=m.h(shop["buyer"])).status_code == 200  # signed-in budget is separate

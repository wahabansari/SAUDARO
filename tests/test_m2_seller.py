"""The seller's own store: create, fill, publish, upload files, and what is refused."""

import io

import pytest
from PIL import Image

from tests.apihelpers import Api
from tests.m2 import Market, add_category, png, sql


@pytest.fixture
def m(api: Api) -> Market:
    add_category("food", "Food")
    add_category("rice", "Rice", parent="food")
    return Market(api)


def code(response) -> str:  # type: ignore[no-untyped-def]
    return str(response.json()["error"]["code"])


def test_email_confirmation_gives_level_one(m: Market) -> None:
    session = m.seller("a@example.com", store=False)
    assert m.client.get("/v1/store", headers=m.h(session)).json() == {
        **m.client.get("/v1/store", headers=m.h(session)).json(),
        "exists": False,
        "level": 1,
        "product_limit": 25,
    }


def test_store_is_created_published_and_listed(m: Market) -> None:
    session = m.seller("a@example.com")
    mine = m.client.get("/v1/store", headers=m.h(session)).json()
    assert mine["slug"] == "karachi-rice-mills" and mine["status"] == "draft" and mine["missing_to_publish"] == []
    assert m.client.get("/v1/stores/karachi-rice-mills").status_code == 404  # a draft store is invisible
    m.publish_store(session)
    assert m.client.get("/v1/stores/karachi-rice-mills").json()["level"] == 1


def test_second_store_for_a_company_and_a_taken_address_are_refused(m: Market) -> None:
    a = m.seller("a@example.com")
    again = m.client.post(
        "/v1/store", json={"display_name": "X Mills", "country": "PK", "city": "Lahore"}, headers=m.h(a)
    )
    assert again.status_code == 409
    b = m.seller("b@example.com", "Other Mills", store=False)
    taken = m.client.post(
        "/v1/store",
        json={"display_name": "Other Mills", "slug": "karachi-rice-mills", "country": "PK", "city": "Lahore"},
        headers=m.h(b),
    )
    assert taken.status_code == 409 and code(taken) == "SLUG_TAKEN"


def test_store_cannot_publish_until_the_page_is_filled(m: Market) -> None:
    session = m.seller("a@example.com", store=False)
    m.client.post(
        "/v1/store", json={"display_name": "Bare Mills", "country": "PK", "city": "Lahore"}, headers=m.h(session)
    )
    refused = m.client.post("/v1/store/publish", headers=m.h(session))
    assert refused.status_code == 422 and code(refused) == "STORE_NOT_READY"
    assert set(refused.json()["error"]["missing"]) == {"about", "main_products"}


def test_importer_only_company_has_no_store(m: Market) -> None:
    importer = m.api.register("imp@example.com")  # role importer
    assert m.client.get("/v1/store", headers=m.h(importer)).status_code == 403


def test_sales_role_can_edit_products_but_not_publish_the_store(m: Market) -> None:
    owner = m.seller("a@example.com")
    sales = m.api.member(owner, "sales@example.com", "sales")
    assert m.client.post("/v1/store/publish", headers=m.h(sales)).status_code == 403
    assert m.client.post("/v1/store/products", json={"title": "Plain Rice"}, headers=m.h(sales)).status_code == 201
    viewer = m.api.member(owner, "viewer@example.com", "viewer")
    assert m.client.post("/v1/store/products", json={"title": "Other Rice"}, headers=m.h(viewer)).status_code == 403
    assert m.client.get("/v1/store/products", headers=m.h(viewer)).status_code == 200


def test_product_goes_live_only_when_ready(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(
        session, category_slug=None, moq_qty=None, moq_unit=None, incoterms=[], price_min=None, price_max=None
    )
    # store still a draft
    not_live = m.client.post(f"/v1/store/products/{item['id']}/publish", headers=m.h(session))
    assert not_live.status_code == 409 and code(not_live) == "STORE_NOT_PUBLISHED"
    m.publish_store(session)
    bad = m.client.post(f"/v1/store/products/{item['id']}/publish", headers=m.h(session))
    assert bad.status_code == 422 and code(bad) == "PRODUCT_NOT_READY"
    assert set(bad.json()["error"]["missing"]) == {"category", "moq", "incoterms", "price", "images"}


def test_product_lifecycle_publish_hide_remove(m: Market) -> None:
    session = m.seller("a@example.com")
    m.publish_store(session)
    live = m.live_product(session)
    assert live["status"] == "published" and live["slug"] == "super-kernel-basmati-rice"
    assert m.client.get("/v1/products/karachi-rice-mills/super-kernel-basmati-rice").status_code == 200
    m.client.post(f"/v1/store/products/{live['id']}/unpublish", headers=m.h(session))
    assert m.client.get("/v1/products/karachi-rice-mills/super-kernel-basmati-rice").status_code == 404
    removed = m.client.delete(f"/v1/store/products/{live['id']}", headers=m.h(session))
    assert removed.status_code == 204
    assert m.client.get(f"/v1/store/products/{live['id']}", headers=m.h(session)).status_code == 404
    history = sql("SELECT field, new_value FROM app.product_history WHERE product_id = $1", live["id"])
    assert {"published", "draft", "removed"} <= {r["new_value"] for r in history}


def test_same_title_gets_a_free_slug(m: Market) -> None:
    session = m.seller("a@example.com")
    a, b = m.product(session, "Basmati"), m.product(session, "Basmati")
    assert (a["slug"], b["slug"]) == ("basmati", "basmati-2")


def test_price_tiers_are_checked(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    url = f"/v1/store/products/{item['id']}/tiers"
    ok = m.client.put(
        url,
        json={
            "tiers": [{"min_qty": 1000, "max_qty": 4999, "unit_price": "1.40"}, {"min_qty": 5000, "unit_price": "1.20"}]
        },
        headers=m.h(session),
    )
    assert ok.status_code == 200 and [t["min_qty"] for t in ok.json()["tiers"]] == [1000, 5000]
    for tiers in (
        [{"min_qty": 1000, "max_qty": 5000, "unit_price": "1.4"}, {"min_qty": 5000, "unit_price": "1.2"}],  # overlap
        [{"min_qty": 1000, "unit_price": "1.4"}, {"min_qty": 5000, "unit_price": "1.2"}],  # open tier not last
        [{"min_qty": 1000, "max_qty": 4999, "unit_price": "1.2"}, {"min_qty": 5000, "unit_price": "1.6"}],  # dearer
        [{"min_qty": 1000, "max_qty": 10, "unit_price": "1.2"}],
    ):
        bad = m.client.put(url, json={"tiers": tiers}, headers=m.h(session))
        assert bad.status_code == 422 and code(bad) == "TIERS_INVALID", tiers


def test_product_limit_follows_the_level(m: Market) -> None:
    session = m.seller("a@example.com")
    for n in range(25):
        m.product(session, f"Rice {n}")
    full = m.client.post("/v1/store/products", json={"title": "One more"}, headers=m.h(session))
    assert full.status_code == 409 and code(full) == "PRODUCT_LIMIT_REACHED"


def test_text_is_cleaned_and_unknown_fields_refused(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session, "Rice <script>alert(1)</script> Pack", summary="<b>Fresh</b> crop")
    assert "<" not in item["title"] and item["summary"] == "Fresh crop"
    odd = m.client.patch(f"/v1/store/products/{item['id']}", json={"status": "published"}, headers=m.h(session))
    assert odd.status_code == 422


def test_another_companys_product_answers_404_like_a_missing_one(m: Market) -> None:
    a = m.seller("a@example.com")
    b = m.seller("b@example.com", "Bravo Exports")
    mine = m.product(a)
    foreign = m.client.get(f"/v1/store/products/{mine['id']}", headers=m.h(b))
    missing = m.client.get("/v1/store/products/11111111-1111-1111-1111-111111111111", headers=m.h(b))
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]
    for method, path in (
        ("patch", ""), ("delete", ""), ("post", "/publish"), ("put", "/tiers"), ("post", "/unpublish"),
    ):  # fmt: skip
        body: dict[str, object] = {"tiers": []} if path == "/tiers" else {}
        r = m.client.request(method, f"/v1/store/products/{mine['id']}{path}", json=body, headers=m.h(b))
        assert r.status_code == 404, (method, path)


# ------------------------------------------------------------------ uploads
def test_image_is_reencoded_to_three_webp_sizes_and_exif_is_gone(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    out = io.BytesIO()
    img = Image.new("RGB", (2000, 1000), (10, 120, 10))
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    img.save(out, format="JPEG", exif=exif)
    done = m.image(session, item["id"], out.getvalue())
    assert done.status_code == 201, done.text
    stored = m.api.storage.in_bucket("public-media")
    assert len(stored) == 3 and all(p.endswith(".webp") for p in stored)
    widths = sorted(Image.open(io.BytesIO(m.api.storage.files[("public-media", p)])).width for p in stored)
    assert widths == [240, 600, 1200]
    for p in stored:
        assert b"SecretCamera" not in m.api.storage.files[("public-media", p)]
    image = done.json()["images"][0]
    assert (image["width"], image["height"]) == (2000, 1000) and image["urls"]["thumb"].endswith("-240.webp")


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("shell.png", b"<?php system($_GET['c']); ?>", 415),  # a name says png, the bytes say otherwise
        ("empty.png", b"", 422),
        ("page.html", b"<html><script>alert(1)</script></html>", 415),
        ("doc.pdf", b"%PDF-1.4\n%%EOF", 415),  # a pdf is not a picture
    ],
)
def test_hostile_files_are_refused_as_pictures(m: Market, name: str, data: bytes, status: int) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    r = m.client.post(
        f"/v1/store/products/{item['id']}/images",
        files={"file": (name, data, "image/png")},
        headers=m.h(session),
    )
    assert r.status_code == status, r.text
    assert m.api.storage.in_bucket("public-media") == []


def test_big_picture_is_refused_before_it_is_stored(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    r = m.image(session, item["id"], png((6100, 10)))
    assert r.status_code == 413 and code(r) == "FILE_TOO_LARGE"
    huge = m.client.post(
        f"/v1/store/products/{item['id']}/images",
        files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * (9 * 1024 * 1024), "image/png")},
        headers=m.h(session),
    )
    assert huge.status_code == 413


def test_at_most_eight_pictures_and_reorder_and_delete(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    for n in range(8):
        r = m.image(session, item["id"], png(color=(n * 20, 0, 0)))
        assert r.status_code == 201
    ninth = m.image(session, item["id"])
    assert ninth.status_code == 409 and code(ninth) == "IMAGE_LIMIT_REACHED"
    ids = [i["id"] for i in r.json()["images"]]
    reordered = m.client.put(
        f"/v1/store/products/{item['id']}/images/order", json={"ids": ids[::-1]}, headers=m.h(session)
    )
    assert [i["id"] for i in reordered.json()["images"]] == ids[::-1]
    partial = m.client.put(f"/v1/store/products/{item['id']}/images/order", json={"ids": ids[:3]}, headers=m.h(session))
    assert partial.status_code == 422
    gone = m.client.delete(f"/v1/store/products/{item['id']}/images/{ids[0]}", headers=m.h(session))
    assert len(gone.json()["images"]) == 7 and len(m.api.storage.in_bucket("public-media")) == 21


def test_storage_outage_is_a_clean_503_with_nothing_saved(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    m.api.storage.down = True
    r = m.image(session, item["id"])
    assert r.status_code == 503 and "traceback" not in r.text.lower()
    m.api.storage.down = False
    assert m.client.get(f"/v1/store/products/{item['id']}", headers=m.h(session)).json()["images"] == []


def test_logo_and_cover(m: Market) -> None:
    session = m.seller("a@example.com")
    logo = m.client.post("/v1/store/logo", files={"file": ("l.png", png(), "image/png")}, headers=m.h(session))
    cover = m.client.post(
        "/v1/store/cover", files={"file": ("c.png", png((1600, 400)), "image/png")}, headers=m.h(session)
    )
    assert logo.status_code == cover.status_code == 200
    body = cover.json()
    assert body["logo"].endswith("-240.webp") and body["cover"].endswith("-1200.webp")


def test_product_documents_are_pdfs_or_pictures_only(m: Market) -> None:
    session = m.seller("a@example.com")
    item = m.product(session)
    url = f"/v1/store/products/{item['id']}/documents"
    form = {"kind": "lab_report", "access": "verified_importers"}
    ok = m.client.post(url, data=form, files={"file": ("lab.png", png(), "image/png")}, headers=m.h(session))
    assert ok.status_code == 201 and ok.json()["documents"][0]["access"] == "verified_importers"
    assert len(m.api.storage.in_bucket("private-docs")) == 1
    scripted = b"%PDF-1.4\n1 0 obj<</Type/Catalog/OpenAction<</S/JavaScript/JS(app.alert(1))>>>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
    for data in (scripted, b"MZ\x90\x00\x03", b"#!/bin/sh\nrm -rf /"):
        r = m.client.post(url, data=form, files={"file": ("x.pdf", data, "application/pdf")}, headers=m.h(session))
        assert r.status_code == 415, data[:8]
    bad_kind = m.client.post(
        url, data={**form, "kind": "virus"}, files={"file": ("a.png", png(), "image/png")}, headers=m.h(session)
    )
    assert bad_kind.status_code == 422


def test_certificates_upload_and_other_company_cannot_delete(m: Market) -> None:
    a = m.seller("a@example.com")
    b = m.seller("b@example.com", "Bravo Exports")
    r = m.client.post(
        "/v1/store/certificates",
        data={
            "type": "halal",
            "number": "H-123",
            "issuer": "PHA",
            "valid_from": "2026-01-01",
            "valid_to": "2028-01-01",
        },
        files={"file": ("h.png", png(), "image/png")},
        headers=m.h(a),
    )
    assert r.status_code == 201 and r.json()[0]["status"] == "pending"
    cert_id = r.json()[0]["id"]
    assert m.client.delete(f"/v1/store/certificates/{cert_id}", headers=m.h(b)).status_code == 404
    old = m.client.post(
        "/v1/store/certificates",
        data={"type": "halal", "number": "H-1", "issuer": "PHA", "valid_from": "2020-01-01", "valid_to": "2021-01-01"},
        files={"file": ("h.png", png(), "image/png")},
        headers=m.h(a),
    )
    assert old.status_code == 422
    assert m.client.delete(f"/v1/store/certificates/{cert_id}", headers=m.h(a)).json() == []

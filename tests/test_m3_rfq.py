"""Module 3, part 1: RFQs, matching, the public board, questions and quotations."""

import io
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from saudaro_api import ratelimit
from saudaro_api.jobs import rfq_expiry
from tests.apihelpers import Api
from tests.m2 import Market, add_category, pdf, png, sql
from tests.test_m2_jobs import run_job


def when(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def day(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).date().isoformat()


FULL: dict[str, Any] = {
    "product_name": "Basmati rice 1121",
    "category": "rice",
    "quantity": "100",
    "unit": "MT",
    "incoterm": "CIF",
    "dest_country": "AE",
    "dest_port": "Jebel Ali",
    "target_price": "900",
    "target_currency": "USD",
}


def quote_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "price": "905",
        "currency": "USD",
        "qty_available": "100",
        "unit": "MT",
        "incoterm": "CIF",
        "port": "Karachi",
        "payment_terms": "L/C at sight",
        "lead_time_days": 21,
        "sample_policy": "free",
        "valid_until": when(14),
    }
    body.update(over)
    return body


def level(company: str, value: int) -> None:
    sql("UPDATE app.companies SET verification_level = $2 WHERE legal_name = $1", company, value)


class World:
    def __init__(self, m: Market) -> None:
        self.m = m
        self.c = m.client
        self.buyer = m.api.register("buyer@example.com", company_name="Dubai Foods", country="AE")
        self.a = self._store("a@example.com", "Karachi Rice Mills", 2)
        self.b = self._store("b@example.com", "Bravo Exports", 2)
        self.low = self._store("c@example.com", "Low Level Traders", 1)  # level 1: not matched to verified RFQs
        self.nostore = m.seller("d@example.com", "Draft Exports")  # a store that was never published

    def _store(self, email: str, name: str, lv: int) -> dict[str, Any]:
        s = self.m.seller(email, name)
        self.m.publish_store(s)
        self.m.live_product(s, f"{name} rice")
        level(name, lv)
        return s

    def h(self, s: dict[str, Any]) -> dict[str, str]:
        return self.m.h(s)

    def draft(self, **over: Any) -> dict[str, Any]:
        r = self.c.post(
            "/v1/rfqs",
            json={**FULL, "quotes_due_at": when(10), "delivery_by": day(40), **over},
            headers=self.h(self.buyer),
        )
        assert r.status_code == 201, r.text
        return dict(r.json())

    def publish(self, **over: Any) -> dict[str, Any]:
        rfq = self.draft(**over)
        r = self.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=self.h(self.buyer))
        assert r.status_code == 200, r.text
        return dict(r.json())

    def quote(self, rfq: dict[str, Any], who: dict[str, Any] | None = None, **over: Any) -> Any:
        return self.c.post(f"/v1/rfqs/{rfq['id']}/quotes", json=quote_body(**over), headers=self.h(who or self.a))


@pytest.fixture
def w(api: Api) -> World:
    add_category("rice", "Rice")
    return World(Market(api))


# ------------------------------------------------------------------ drafts and publish
def test_a_partial_draft_is_saved_and_only_the_buyer_reads_it(w: World) -> None:
    r = w.c.post("/v1/rfqs", json={"product_name": "Basmati"}, headers=w.h(w.buyer))
    assert r.status_code == 201 and r.json()["number"] is None and r.json()["status"] == "draft"
    rid = r.json()["id"]
    assert w.c.get(f"/v1/rfqs/{rid}", headers=w.h(w.a)).status_code == 404  # another company
    assert w.c.get(f"/v1/rfqs/{rid}").status_code == 401
    assert w.c.post("/v1/rfqs", json={"product_name": "x"}, headers=w.h(w.a)).status_code in (403, 422)  # exporter


def test_a_viewer_cannot_create_or_publish(w: World) -> None:
    viewer = w.m.api.member(w.buyer, "viewer@example.com", "viewer")
    assert w.c.post("/v1/rfqs", json={"product_name": "Basmati"}, headers=w.h(viewer)).status_code == 403
    rfq = w.draft()
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=w.h(viewer)).status_code == 403
    assert w.c.get(f"/v1/rfqs/{rfq['id']}", headers=w.h(viewer)).status_code == 200  # viewers may read


def test_unknown_fields_and_bad_values_are_refused(w: World) -> None:
    h = w.h(w.buyer)
    assert w.c.post("/v1/rfqs", json={"price_floor": 1}, headers=h).status_code == 422
    assert w.c.post("/v1/rfqs", json={"quantity": "-1"}, headers=h).status_code == 422
    assert w.c.post("/v1/rfqs", json={"category": "nope"}, headers=h).status_code == 422
    html = w.c.post("/v1/rfqs", json={"product_name": "<script>alert(1)</script>Rice"}, headers=h)
    assert html.status_code == 201 and "<" not in html.json()["product_name"]


def test_publish_names_every_missing_field(w: World) -> None:
    rid = w.c.post("/v1/rfqs", json={"product_name": "Basmati"}, headers=w.h(w.buyer)).json()["id"]
    r = w.c.post(f"/v1/rfqs/{rid}/publish", headers=w.h(w.buyer))
    assert r.status_code == 422 and r.json()["error"]["code"] == "RFQ_INCOMPLETE"
    named = {e["field"] for e in r.json()["error"]["field_errors"]}
    assert {"quantity", "incoterm", "dest_country", "quotes_due_at", "delivery_by", "category"} <= named


def test_dates_are_checked_on_save_and_publish(w: World) -> None:
    h = w.h(w.buyer)
    assert w.c.post("/v1/rfqs", json={**FULL, "quotes_due_at": when(-1)}, headers=h).status_code == 422
    assert (
        w.c.post("/v1/rfqs", json={**FULL, "quotes_due_at": when(61)}, headers=h).status_code == 422
    )  # 60 days at most
    rfq = w.draft()
    early = w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"delivery_by": day(5)}, headers=h)
    assert early.status_code == 422  # delivery before the deadline
    far = w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"delivery_by": day(900)}, headers=h)
    assert far.status_code == 422  # more than 2 years away
    assert w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"delivery_by": None}, headers=h).status_code == 200
    named = w.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=h)
    assert named.status_code == 422 and named.json()["error"]["code"] == "RFQ_INCOMPLETE"  # delivery_by missing


def test_publish_assigns_a_number_matches_stores_and_cannot_repeat(w: World) -> None:
    rfq = w.publish()
    year = datetime.now(UTC).year
    assert rfq["status"] == "open" and rfq["number"] == f"RFQ-{year}-00001"
    assert [e["kind"] for e in rfq["events"]][:1] == ["matched"] or "posted" in {e["kind"] for e in rfq["events"]}
    matched = {
        r["store_company_id"]
        for r in sql("SELECT store_company_id FROM app.rfq_matches WHERE rfq_id = $1::uuid", rfq["id"])
    }
    names = {
        r["legal_name"] for r in sql("SELECT legal_name FROM app.companies WHERE id = ANY($1::uuid[])", list(matched))
    }
    assert names == {
        "Karachi Rice Mills",
        "Bravo Exports",
    }  # level 2 and a rice product; not Low Level, not the draft store
    assert w.publish()["number"] == f"RFQ-{year}-00002"
    again = w.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=w.h(w.buyer))
    assert again.status_code == 409 and again.json()["error"]["code"] == "RFQ_NOT_OPEN"


def test_the_home_page_counts_open_requests(w: World) -> None:
    w.publish()
    w.publish()
    assert w.c.get("/v1/home").json()["totals"]["open_rfqs"] == 2


def test_match_preview_returns_only_a_count(w: World) -> None:
    r = w.c.post("/v1/rfqs/match-preview", json={"category": "rice"}, headers=w.h(w.buyer))
    assert r.status_code == 200 and r.json() == {"count": 2}
    assert w.c.post(
        "/v1/rfqs/match-preview", json={"category": "rice", "visibility": "private_link"}, headers=w.h(w.buyer)
    ).json() == {"count": 0}
    assert w.c.post(
        "/v1/rfqs/match-preview", json={"category": "rice", "supplier_country": "AE"}, headers=w.h(w.buyer)
    ).json() == {"count": 0}
    assert w.c.post(
        "/v1/rfqs/match-preview", json={"category": "rice", "required_certs": ["halal"]}, headers=w.h(w.buyer)
    ).json() == {"count": 0}


def test_private_link_is_shown_once_and_hashed(w: World) -> None:
    rfq = w.publish(visibility="private_link")
    token = rfq["private_link"]
    assert token and len(token) >= 40
    assert w.c.get(f"/v1/rfqs/{rfq['id']}", headers=w.h(w.buyer)).json()["private_link"] is None
    stored = sql("SELECT link_hash FROM app.rfqs WHERE id = $1::uuid", rfq["id"])[0]["link_hash"]
    assert stored and token not in stored
    assert sql("SELECT count(*) AS n FROM app.rfq_matches WHERE rfq_id = $1::uuid", rfq["id"])[0]["n"] == 0
    assert w.c.get(f"/v1/rfqs/link/{token}").status_code == 200  # a guest with the link sees the public fields
    assert w.c.get("/v1/rfqs/link/not-the-token").status_code == 404
    board = w.c.get("/v1/board").json()["items"]
    assert all(i["number"] != rfq["number"] for i in board)  # never listed
    rotated = w.c.post(f"/v1/rfqs/{rfq['id']}/rotate-link", headers=w.h(w.buyer)).json()["private_link"]
    assert (
        w.c.get(f"/v1/rfqs/link/{token}").status_code == 404 and w.c.get(f"/v1/rfqs/link/{rotated}").status_code == 200
    )
    # a store with the link may quote even though it was not matched
    r = w.c.post(f"/v1/rfqs/{rfq['id']}/quotes?link={rotated}", json=quote_body(), headers=w.h(w.low))
    assert r.status_code == 201, r.text


# ------------------------------------------------------------------ edit, extend, close, cancel
def test_edit_rules_before_and_after_a_quotation(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.publish()
    assert w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"incoterm": "FOB"}, headers=h).json()["incoterm"] == "FOB"
    assert w.quote(rfq).status_code == 201
    locked = w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"incoterm": "CIF"}, headers=h)
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "RFQ_LOCKED_FIELD"
    ok = w.c.patch(f"/v1/rfqs/{rfq['id']}", json={"specs": "Moisture under 12%"}, headers=h)
    assert ok.status_code == 200 and ok.json()["specs"] == "Moisture under 12%"
    kinds = [e["kind"] for e in ok.json()["events"]]
    assert "edited" in kinds and "quote_received" in kinds


def test_extend_close_cancel(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.publish()
    assert (
        w.c.post(f"/v1/rfqs/{rfq['id']}/extend", json={"quotes_due_at": when(5)}, headers=h).status_code == 422
    )  # earlier
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/extend", json={"quotes_due_at": when(20)}, headers=h).status_code == 200
    assert (
        w.c.post(f"/v1/rfqs/{rfq['id']}/extend", json={"quotes_due_at": when(70)}, headers=h).status_code == 422
    )  # past 60 days
    assert w.quote(rfq).status_code == 201
    cancel = w.c.post(f"/v1/rfqs/{rfq['id']}/cancel", headers=h)
    assert cancel.status_code == 409  # a quotation exists: close it instead
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/close", headers=h).json()["status"] == "closed"
    late = w.c.post(f"/v1/rfqs/{rfq['id']}/extend", json={"quotes_due_at": when(25)}, headers=h)
    assert late.status_code == 409 and late.json()["error"]["code"] == "RFQ_NOT_OPEN"
    assert w.quote(rfq, w.b).status_code == 409  # closed: no new quotations
    fresh = w.publish()
    assert w.c.post(f"/v1/rfqs/{fresh['id']}/cancel", headers=h).json()["status"] == "cancelled"
    assert w.c.get("/v1/board").json()["items"] == []


def test_list_counts_and_filters(w: World) -> None:
    h = w.h(w.buyer)
    w.draft()
    open_rfq = w.publish()
    w.quote(open_rfq)
    page = w.c.get("/v1/rfqs", headers=h).json()
    assert page["counts"]["draft"] == 1 and page["counts"]["open"] == 1 and page["counts"]["quotes_received"] == 1
    assert [i["quote_count"] for i in w.c.get("/v1/rfqs?status=open", headers=h).json()["items"]] == [1]
    assert len(w.c.get("/v1/rfqs?status=draft", headers=h).json()["items"]) == 1
    assert w.c.get("/v1/rfqs?status=bogus", headers=h).status_code == 422
    assert (
        w.c.get("/v1/rfqs", headers=w.h(w.a)).status_code == 403
        or w.c.get("/v1/rfqs", headers=w.h(w.a)).json()["items"] == []
    )


# ------------------------------------------------------------------ attachments
def test_attachments_limit_types_and_links(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.draft()
    for _ in range(8):
        r = w.c.post(
            f"/v1/rfqs/{rfq['id']}/attachments", files={"file": ("spec.pdf", pdf(), "application/pdf")}, headers=h
        )
        assert r.status_code == 201, r.text
    ninth = w.c.post(
        f"/v1/rfqs/{rfq['id']}/attachments", files={"file": ("spec.pdf", pdf(), "application/pdf")}, headers=h
    )
    assert ninth.status_code == 409 and ninth.json()["error"]["code"] == "ATTACHMENT_LIMIT"
    files = w.c.get(f"/v1/rfqs/{rfq['id']}", headers=h).json()["attachments"]
    link = w.c.get(f"/v1/rfqs/{rfq['id']}/attachments/{files[0]['id']}/link", headers=h).json()
    assert link["expires_in"] == 60 and "deal-files" in link["url"]
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/attachments/{files[0]['id']}/link", headers=w.h(w.a)).status_code == 404
    assert w.c.delete(f"/v1/rfqs/{rfq['id']}/attachments/{files[0]['id']}", headers=h).status_code == 204


def test_attachment_content_is_checked_not_the_name(w: World) -> None:
    h = w.h(w.buyer)
    rid = w.draft()["id"]
    named_pdf = w.c.post(f"/v1/rfqs/{rid}/attachments", files={"file": ("a.pdf", png(), "application/pdf")}, headers=h)
    assert named_pdf.status_code == 201 and named_pdf.json()["attachments"][0]["mime"] == "image/png"  # type from bytes
    exe = w.c.post(
        f"/v1/rfqs/{rid}/attachments", files={"file": ("a.pdf", b"MZ\x90\x00not a pdf", "application/pdf")}, headers=h
    )
    assert exe.status_code == 415
    macro = io.BytesIO()
    with zipfile.ZipFile(macro, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/vbaProject.bin", b"macro")
    bad = w.c.post(
        f"/v1/rfqs/{rid}/attachments",
        files={"file": ("a.xlsx", macro.getvalue(), "application/octet-stream")},
        headers=h,
    )
    assert bad.status_code == 415


# ------------------------------------------------------------------ board
PUBLIC_FIELDS = {
    "number",
    "product_name",
    "category",
    "quantity",
    "unit",
    "dest_country",
    "dest_port",
    "incoterm",
    "quote_count",
    "quotes_due_at",
    "target_price",
    "target_currency",
}


def test_guest_board_shows_only_public_fields(w: World) -> None:
    hidden = w.publish()
    shown = w.publish(target_visible=True)
    items = w.c.get("/v1/board").json()["items"]
    assert len(items) == 2
    for item in items:
        assert set(item) <= PUBLIC_FIELDS  # no buyer, company, attachment or id
    by = {i["number"]: i for i in items}
    assert "target_price" not in by[hidden["number"]] or by[hidden["number"]]["target_price"] is None
    assert by[shown["number"]]["target_price"] == "900.00"
    totals = w.c.get("/v1/board").json()["totals"]
    assert totals["open_now"] == 2 and totals["countries_asking"] == 1
    assert w.c.get("/v1/board?category=rice&country=AE&incoterm=CIF").json()["items"]
    assert w.c.get("/v1/board?country=PK").json()["items"] == []
    assert w.c.get("/v1/board?bogus=1").status_code in (200, 422)


def test_board_detail_hides_the_buyer_until_the_store_quotes(w: World) -> None:
    rfq = w.publish()
    guest = w.c.get(f"/v1/board/{rfq['number']}").json()
    assert guest["full"] is False and guest["buyer_name"] is None and "specs" in guest and guest["specs"] is None
    assert w.c.get("/v1/board/RFQ-2099-99999").status_code == 404
    assert w.c.get("/v1/board/not-a-number").status_code == 422
    seen = w.c.get(f"/v1/board/{rfq['number']}", headers=w.h(w.a)).json()
    assert seen.get("full") is True, seen
    assert seen["buyer_name"] is None and seen["attachments"] is None
    w.c.post(
        f"/v1/rfqs/{rfq['id']}/attachments", files={"file": ("s.pdf", pdf(), "application/pdf")}, headers=w.h(w.buyer)
    )
    assert w.quote(rfq).status_code == 201
    after = w.c.get(f"/v1/board/{rfq['number']}", headers=w.h(w.a)).json()
    assert after["buyer_name"] == "Dubai Foods" and len(after["attachments"]) == 1 and after["my_quote_id"]
    still_blind = w.c.get(f"/v1/board/{rfq['number']}", headers=w.h(w.b)).json()
    assert still_blind["buyer_name"] is None and still_blind["quote_count"] == 1  # a competitor sees only the count


def test_for_me_lists_matched_rfqs_and_needs_a_store(w: World) -> None:
    rfq = w.publish()
    mine = w.c.get("/v1/rfqs/for-me", headers=w.h(w.a)).json()["items"]
    assert [i["number"] for i in mine] == [rfq["number"]] and mine[0]["quoted"] is False
    assert w.c.get("/v1/rfqs/for-me", headers=w.h(w.low)).json()["items"] == []
    nostore = w.c.get("/v1/rfqs/for-me", headers=w.h(w.nostore))
    assert nostore.status_code == 403 and nostore.json()["error"]["code"] == "NO_STORE"
    w.quote(rfq)
    assert w.c.get("/v1/rfqs/for-me?status=new", headers=w.h(w.a)).json()["items"] == []
    assert len(w.c.get("/v1/rfqs/for-me?status=quoted", headers=w.h(w.a)).json()["items"]) == 1


def test_invited_rfq_reaches_only_invited_stores(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.draft(visibility="invited")
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=h).status_code == 422  # nobody invited yet
    assert (
        w.c.post(f"/v1/rfqs/{rfq['id']}/invites", json={"store_slugs": ["bravo-exports"]}, headers=h).status_code == 200
    )
    assert (
        w.c.post(f"/v1/rfqs/{rfq['id']}/invites", json={"store_slugs": ["no-such-store"]}, headers=h).status_code == 422
    )
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/publish", headers=h).status_code == 200
    assert len(w.c.get("/v1/rfqs/for-me", headers=w.h(w.b)).json()["items"]) == 1
    assert w.c.get("/v1/rfqs/for-me", headers=w.h(w.a)).json()["items"] == []
    assert w.quote(rfq, w.a).status_code == 404  # an invited RFQ does not exist for other stores
    assert w.c.get("/v1/board").json()["items"] == []


# ------------------------------------------------------------------ questions
def test_questions_and_answers(w: World) -> None:
    rfq = w.publish()
    asked = w.c.post(
        f"/v1/rfqs/{rfq['id']}/questions", json={"question": "Is 5 percent broken fine?"}, headers=w.h(w.a)
    )
    assert asked.status_code == 201
    qid = asked.json()["id"]
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/questions", json={"question": "x"}, headers=w.h(w.a)).status_code == 422
    assert w.c.post(
        f"/v1/rfqs/{rfq['id']}/questions", json={"question": "Can you ship early?"}, headers=w.h(w.low)
    ).status_code in (403, 404)
    buyer_view = w.c.get(f"/v1/rfqs/{rfq['id']}/questions", headers=w.h(w.buyer)).json()["items"]
    assert buyer_view[0]["store_name"] == "Karachi Rice Mills"
    answered = w.c.post(
        f"/v1/rfqs/{rfq['id']}/questions/{qid}/answer", json={"answer": "Yes.", "is_public": True}, headers=w.h(w.buyer)
    )
    assert answered.status_code == 200 and answered.json()["is_public"] is True
    assert (
        w.c.post(
            f"/v1/rfqs/{rfq['id']}/questions/{qid}/answer", json={"answer": "Again"}, headers=w.h(w.buyer)
        ).status_code
        == 409
    )
    assert (
        w.c.post(f"/v1/rfqs/{rfq['id']}/questions/{qid}/answer", json={"answer": "Hi"}, headers=w.h(w.a)).status_code
        == 404
    )
    other = w.c.get(f"/v1/rfqs/{rfq['id']}/my-questions", headers=w.h(w.b)).json()
    assert [q["answer"] for q in other] == [
        "Yes."
    ]  # a public answer is visible to the other store, the asker stays hidden
    w.c.post(f"/v1/rfqs/{rfq['id']}/close", headers=w.h(w.buyer))
    closed = w.c.post(f"/v1/rfqs/{rfq['id']}/questions", json={"question": "Still open?"}, headers=w.h(w.b))
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "RFQ_NOT_OPEN"


# ------------------------------------------------------------------ quotations
def test_send_quotation_rules(w: World) -> None:
    rfq = w.publish()
    ok = w.quote(rfq)
    assert ok.status_code == 201 and ok.json()["status"] == "sent" and ok.json()["version"] == 1
    dup = w.quote(rfq)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "QUOTE_EXISTS"
    outsider = w.quote(rfq, w.low)
    assert outsider.status_code == 403 and outsider.json()["error"]["code"] == "NOT_MATCHED"
    nostore = w.quote(rfq, w.nostore)
    assert nostore.status_code == 403 and nostore.json()["error"]["code"] == "NO_STORE"
    assert w.c.post(f"/v1/rfqs/{rfq['id']}/quotes", json=quote_body(), headers=w.h(w.buyer)).status_code == 403
    assert w.quote(rfq, w.b, valid_until=when(100)).status_code == 422  # validity past 90 days
    assert w.quote(rfq, w.b, valid_until=when(-1)).status_code == 422
    assert w.quote(rfq, w.b, incoterm="XYZ").status_code == 422
    assert w.quote(rfq, w.b, product_slug="not-mine").status_code == 422


def test_a_mistyped_quotation_needs_confirmation(w: World) -> None:
    rfq = w.publish()
    r = w.quote(rfq, price="90000")
    assert r.status_code == 422 and r.json()["error"]["code"] == "QUOTE_OUT_OF_RANGE"
    assert w.quote(rfq, price="90000", confirm=True).status_code == 201
    r2 = w.quote(rfq, w.b, qty_available="999999")
    assert r2.status_code == 422 and r2.json()["error"]["code"] == "QUOTE_OUT_OF_RANGE"
    assert w.quote(rfq, w.b, price="1000", currency="EUR").status_code == 201  # no comparison across currencies


def test_revisions_keep_history_and_withdraw_frees_the_slot(w: World) -> None:
    rfq = w.publish()
    qid = w.quote(rfq).json()["id"]
    h = w.h(w.a)
    for price, version in (("895", 2), ("880", 3)):
        r = w.c.patch(f"/v1/quotes/{qid}", json={"price": price}, headers=h)
        assert r.status_code == 200 and r.json()["version"] == version and r.json()["status"] == "revised"
    assert sql("SELECT count(*) AS n FROM app.quotation_versions WHERE quotation_id = $1::uuid", qid)[0]["n"] == 2
    assert w.c.patch(f"/v1/quotes/{qid}", json={}, headers=h).status_code == 422
    assert (
        w.c.patch(f"/v1/quotes/{qid}", json={"price": "1"}, headers=w.h(w.b)).status_code == 404
    )  # not their quotation
    assert w.c.post(f"/v1/quotes/{qid}/withdraw", headers=h).json()["status"] == "withdrawn"
    assert w.c.post(f"/v1/quotes/{qid}/withdraw", headers=h).status_code == 409
    assert w.quote(rfq).status_code == 201  # a withdrawn quotation frees the slot


def test_buyer_sees_all_quotes_with_tags_and_sorting_sellers_see_none(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.publish()
    w.quote(rfq, w.a, price="905", lead_time_days=21)
    w.quote(rfq, w.b, price="884", lead_time_days=30)
    items = w.c.get(f"/v1/rfqs/{rfq['id']}/quotes", headers=h).json()["items"]
    assert [i["price"] for i in items] == ["884.00", "905.00"]
    tags = {i["store"]["name"]: i["tags"] for i in items}
    assert "lowest_price" in tags["Bravo Exports"] and "fastest" in tags["Karachi Rice Mills"]
    assert items[0]["store"]["level"] == 2
    lead = w.c.get(f"/v1/rfqs/{rfq['id']}/quotes?sort=lead_time", headers=h).json()["items"]
    assert lead[0]["lead_time_days"] == 21
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/quotes?verified=true", headers=h).json()["items"]
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/quotes?sort=bogus", headers=h).status_code == 422
    for who in (w.a, w.b, w.low):  # sellers and outsiders never list quotations
        assert w.c.get(f"/v1/rfqs/{rfq['id']}/quotes", headers=w.h(who)).status_code == 404


def test_compare_takes_up_to_five_quotes(w: World) -> None:
    h = w.h(w.buyer)
    rfq = w.publish()
    ids = [w.quote(rfq, who).json()["id"] for who in (w.a, w.b)]
    ok = w.c.get(f"/v1/rfqs/{rfq['id']}/compare", params={"quote_ids": ids}, headers=h)
    assert ok.status_code == 200 and len(ok.json()["items"]) == 2 and "certificates" in ok.json()["items"][0]
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/compare", params={"quote_ids": ids * 3}, headers=h).status_code in (200, 422)
    six = [f"00000000-0000-0000-0000-00000000000{i}" for i in range(6)]
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/compare", params={"quote_ids": six}, headers=h).status_code == 422
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/compare", params={"quote_ids": [six[0]]}, headers=h).status_code == 404
    assert w.c.get(f"/v1/rfqs/{rfq['id']}/compare", headers=h).status_code == 422


def test_quote_pdf_upload(w: World) -> None:
    rfq = w.publish()
    qid = w.quote(rfq).json()["id"]
    h = w.h(w.a)
    ok = w.c.post(f"/v1/quotes/{qid}/file", files={"file": ("q.pdf", pdf(), "application/pdf")}, headers=h)
    assert ok.status_code == 200 and ok.json()["has_file"] is True
    bad = w.c.post(f"/v1/quotes/{qid}/file", files={"file": ("q.pdf", png(), "application/pdf")}, headers=h)
    assert bad.status_code == 415
    assert (
        w.c.post(
            f"/v1/quotes/{qid}/file", files={"file": ("q.pdf", pdf(), "application/pdf")}, headers=w.h(w.b)
        ).status_code
        == 404
    )


# ------------------------------------------------------------------ limits, expiry, database
def test_new_companies_have_a_lower_quotation_limit(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratelimit, "QUOTE_SEND_NEW", ratelimit.Limit("quote_send_new", 1, 86400))
    first, second = w.publish(), w.publish()
    assert w.quote(first).status_code == 201
    limited = w.quote(second)
    assert limited.status_code == 429 and "retry_after" in limited.json()["error"]


def test_rfq_creation_limit(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratelimit, "RFQ_CREATE_NEW", ratelimit.Limit("rfq_create_new", 2, 86400))
    w.draft(), w.draft()
    assert w.c.post("/v1/rfqs", json={"product_name": "Third"}, headers=w.h(w.buyer)).status_code == 429


def test_expiry_job_closes_old_rfqs_and_is_safe_twice(w: World) -> None:
    rfq = w.publish()
    qid = w.quote(rfq).json()["id"]
    sql("UPDATE app.rfqs SET quotes_due_at = now() - interval '1 minute' WHERE id = $1::uuid", rfq["id"])
    assert run_job(rfq_expiry.expire_rfqs) == 1
    assert run_job(rfq_expiry.expire_rfqs) == 0  # second run changes nothing
    row = sql("SELECT status FROM app.rfqs WHERE id = $1::uuid", rfq["id"])[0]
    assert row["status"] == "expired"
    assert sql("SELECT status FROM app.quotations WHERE id = $1::uuid", qid)[0]["status"] == "expired"
    assert w.c.get(f"/v1/rfqs/{rfq['id']}", headers=w.h(w.buyer)).json()["events"][0]["kind"] == "expired"
    assert w.quote(rfq, w.b).status_code == 409


def test_the_api_role_cannot_write_the_rfq_number_or_the_counter(w: World) -> None:
    import asyncio

    import asyncpg

    from tests.conftest import APP_URL

    async def attempt(statement: str) -> str:
        conn = await asyncpg.connect(APP_URL.replace("postgresql+asyncpg", "postgresql"))
        try:
            await conn.execute(statement)
            return "ok"
        except asyncpg.PostgresError as exc:
            return type(exc).__name__
        finally:
            await conn.close()

    assert asyncio.run(attempt("UPDATE app.rfq_counters SET last_value = 0")) != "ok"
    assert asyncio.run(attempt("UPDATE app.rfqs SET buyer_company_id = buyer_company_id")) != "ok"
    assert asyncio.run(attempt("UPDATE app.rfq_events SET kind = 'closed'")) != "ok"
    assert asyncio.run(attempt("DELETE FROM app.quotation_versions")) != "ok"

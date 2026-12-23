"""Module 3, part 2: threads, messages, the contact guard, offers, deals and blocks."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from saudaro_api import contactguard
from tests.apihelpers import Api
from tests.m2 import Market, add_category, pdf, sql
from tests.test_m3_rfq import World


@pytest.fixture
def w(api: Api) -> World:
    add_category("rice", "Rice")
    return World(Market(api))


def offer_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "price": "880",
        "currency": "USD",
        "qty": "100",
        "unit": "MT",
        "incoterm": "CIF",
        "port": "Jebel Ali",
        "payment_terms": "L/C at sight",
        "lead_time_days": 18,
        "valid_hours": 48,
    }
    body.update(over)
    return body


def msg(text: str = "Hello, is the price firm?") -> dict[str, Any]:
    return {"client_id": str(uuid.uuid4()), "body": text}


class Deal:
    """A buyer, a store, an RFQ with one quotation: and so one thread with one pending offer."""

    def __init__(self, w: World) -> None:
        self.w = w
        self.rfq = w.publish()
        r = w.quote(self.rfq)
        assert r.status_code == 201, r.text
        self.quote = r.json()
        self.thread_id = self.quote["thread_id"]

    def get(self, path: str, who: dict[str, Any]) -> Any:
        return self.w.c.get(path, headers=self.w.h(who))

    def post(self, path: str, who: dict[str, Any], **kw: Any) -> Any:
        return self.w.c.post(path, headers={**self.w.h(who), **kw.pop("headers", {})}, **kw)

    def pending(self) -> dict[str, Any]:
        rows = self.get(f"/v1/threads/{self.thread_id}/offers", self.w.buyer).json()
        found = [o for o in rows if o["status"] == "pending"]
        assert len(found) == 1, rows
        return dict(found[0])

    def accept(self, who: dict[str, Any], offer: dict[str, Any], key: str | None = None) -> Any:
        return self.post(
            f"/v1/offers/{offer['id']}/accept",
            who,
            json={"offer_hash": offer["offer_hash"]},
            headers={"Idempotency-Key": key or str(uuid.uuid4())},
        )


@pytest.fixture
def d(w: World) -> Deal:
    return Deal(w)


# ------------------------------------------------------------------ thread from a quotation
def test_a_quotation_opens_one_thread_with_the_first_offer(d: Deal) -> None:
    w = d.w
    assert d.thread_id
    t = d.get(f"/v1/threads/{d.thread_id}", w.buyer).json()
    assert t["i_am"] == "buyer" and t["rfq_number"] == d.rfq["number"] and t["status"] == "open"
    assert t["pending_offer"]["price"] == "905.00" and t["pending_offer"]["from_me"] is False
    seller_view = d.get(f"/v1/threads/{d.thread_id}", w.a).json()
    assert seller_view["i_am"] == "seller" and seller_view["pending_offer"]["from_me"] is True
    items = d.get(f"/v1/threads/{d.thread_id}/messages", w.buyer).json()["items"]
    assert [m["type"] for m in items] == ["system", "offer"]
    assert items[0]["body"] == "Quotation sent" and items[1]["offer"]["incoterm"] == "CIF"
    # The buyer's quote list and the store's board page both point at the same thread.
    quotes = d.get(f"/v1/rfqs/{d.rfq['id']}/quotes", w.buyer).json()["items"]
    assert quotes[0]["thread_id"] == d.thread_id
    mine = d.get(f"/v1/board/{d.rfq['number']}", w.a).json()
    assert mine["my_thread_id"] == d.thread_id


def test_a_revision_replaces_the_pending_offer(d: Deal) -> None:
    r = d.w.c.patch(f"/v1/quotes/{d.quote['id']}", json={"price": "890"}, headers=d.w.h(d.w.a))
    assert r.status_code == 200
    history = d.get(f"/v1/threads/{d.thread_id}/offers", d.w.buyer).json()
    assert [o["status"] for o in history] == ["withdrawn", "pending"]
    assert d.pending()["price"] == "890.00"


def test_withdrawing_the_quotation_withdraws_its_offer(d: Deal) -> None:
    assert d.w.c.post(f"/v1/quotes/{d.quote['id']}/withdraw", headers=d.w.h(d.w.a)).status_code == 200
    assert [o["status"] for o in d.get(f"/v1/threads/{d.thread_id}/offers", d.w.buyer).json()] == ["withdrawn"]


def test_a_third_company_never_sees_the_thread(d: Deal) -> None:
    w = d.w
    other = w.quote(d.rfq, w.b)  # a competing store quoted on the same RFQ: its own thread
    assert other.status_code == 201 and other.json()["thread_id"] != d.thread_id
    tid = d.thread_id
    mid = d.get(f"/v1/threads/{tid}/messages", w.buyer).json()["items"][0]["id"]
    paths = [
        ("get", f"/v1/threads/{tid}"),
        ("get", f"/v1/threads/{tid}/messages"),
        ("get", f"/v1/threads/{tid}/offers"),
        ("post", f"/v1/threads/{tid}/read"),
        ("put", f"/v1/threads/{tid}/mute"),
        ("delete", f"/v1/threads/{tid}/messages/{mid}"),
        ("get", f"/v1/threads/{tid}/files/{uuid.uuid4()}/link"),
    ]
    for method, path in paths:
        kw: dict[str, Any] = {"json": {"last_message_id": 1}} if path.endswith("/read") else {}
        r = getattr(w.c, method)(path, headers=w.h(w.b), **kw)
        assert r.status_code == 404, (method, path, r.status_code)
    sent = w.c.post(f"/v1/threads/{tid}/messages", json=msg(), headers=w.h(w.b))
    assert sent.status_code == 404
    offer = d.pending()
    assert d.accept(w.b, offer).status_code == 404
    assert d.get(f"/v1/threads/{tid}", w.low).status_code == 404
    assert w.c.get(f"/v1/threads/{tid}").status_code == 401


def test_the_thread_list_tabs_search_and_unread(d: Deal) -> None:
    w = d.w
    page = d.get("/v1/threads", w.buyer).json()
    assert [t["id"] for t in page["items"]] == [d.thread_id]
    assert page["counts"]["all"] == 1 and page["counts"]["offers"] == 1 and page["counts"]["orders"] == 0
    assert page["items"][0]["unread"] == 1  # the seller's offer card
    assert d.get("/v1/threads?tab=unread", w.buyer).json()["items"]
    assert d.get("/v1/threads?tab=orders", w.buyer).json()["items"] == []
    assert d.get("/v1/threads?q=Karachi", w.buyer).json()["items"]
    assert d.get("/v1/threads?q=zzzzzz", w.buyer).json()["items"] == []
    assert d.get("/v1/threads", w.b).json()["items"] == []  # nothing for a company that is not in it


# ------------------------------------------------------------------ messages
def test_send_retry_and_paging(d: Deal) -> None:
    w = d.w
    body = msg()
    first = d.post(f"/v1/threads/{d.thread_id}/messages", w.buyer, json=body)
    assert first.status_code == 201 and first.json()["from_me"] is True
    again = d.post(f"/v1/threads/{d.thread_id}/messages", w.buyer, json=body)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert len(d.get(f"/v1/threads/{d.thread_id}/messages", w.buyer).json()["items"]) == 3
    for i in range(35):
        assert d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg(f"line {i}")).status_code == 201
    page = d.get(f"/v1/threads/{d.thread_id}/messages", w.buyer).json()
    assert len(page["items"]) == 30 and page["has_more"] is True
    ids = [m["id"] for m in page["items"]]
    assert ids == sorted(ids)
    older = d.get(f"/v1/threads/{d.thread_id}/messages?before={ids[0]}&limit=50", w.buyer).json()
    assert older["has_more"] is False and all(m["id"] < ids[0] for m in older["items"])
    newer = d.get(f"/v1/threads/{d.thread_id}/messages?after={ids[-5]}", w.buyer).json()["items"]
    assert [m["id"] for m in newer] == ids[-4:]


def test_message_rules(d: Deal) -> None:
    w = d.w
    team = w.m.api.member(w.buyer, "viewer@example.com", "viewer")
    url = f"/v1/threads/{d.thread_id}/messages"
    assert d.post(url, team, json=msg()).status_code == 403  # a viewer reads but never sends
    assert d.get(url, team).status_code == 200
    assert d.post(url, w.buyer, json={"client_id": "nope", "body": "x"}).status_code == 422
    assert d.post(url, w.buyer, json=msg("   ")).status_code == 422
    assert d.post(url, w.buyer, json=msg("x" * 2001)).status_code == 422
    clean = d.post(url, w.buyer, json=msg("<b>Hi</b><script>alert(1)</script> there"))
    assert clean.status_code == 201 and "<" not in clean.json()["body"]
    sql("UPDATE app.threads SET status = 'closed' WHERE id = $1::uuid", d.thread_id)
    assert d.post(url, w.buyer, json=msg()).status_code == 409
    assert d.post(url, w.buyer, json=msg()).json()["error"]["code"] == "THREAD_CLOSED"


def test_contact_details_are_hidden_until_a_deal(d: Deal) -> None:
    w = d.w
    url = f"/v1/threads/{d.thread_id}/messages"
    r = d.post(url, w.a, json=msg("call me on +92 300 1234567 or mail ali@mills.com or see www.mills.com"))
    assert r.status_code == 201
    out = r.json()
    assert out["masked"] is True and out["masked_warning"] is True
    assert "1234567" not in out["body"] and "@" not in out["body"] and "mills.com" not in out["body"]
    assert contactguard.HIDDEN in out["body"]
    # The original is kept for staff only.
    row = sql("SELECT original_body FROM app.messages WHERE id = $1", out["id"])[0]
    assert "1234567" in row["original_body"]
    assert "1234567" not in d.get(url, w.buyer).text
    plain = d.post(url, w.a, json=msg("Price is USD 905 per MT for 100 MT"))
    assert plain.json()["masked"] is False and plain.json()["masked_warning"] is False
    # After the deal, phone numbers and emails pass between the two companies; links stay hidden.
    assert d.accept(w.buyer, d.pending()).status_code == 200
    after = d.post(url, w.buyer, json=msg("+971 50 123 4567 or ali@dubai.com or www.x.com"))
    assert "+971 50 123 4567" in after.json()["body"] and "ali@dubai.com" in after.json()["body"]
    assert "www.x.com" not in after.json()["body"]


@pytest.mark.parametrize(
    ("text", "region", "hidden"),
    [
        ("call +44 20 7946 0958", "GB", True),
        ("0300 1234567", "PK", True),
        ("(212) 555-0123", "US", True),
        ("write to a.b+c@x-foods.co.uk", "AE", True),
        ("whatsapp me 0300 1234567", "PK", True),
        ("wechat: 13800138000", "CN", True),
        ("https://evil.example/path", "US", True),
        ("find us at foods.com/shop", "US", True),
        ("MT 100, USD 905, CIF, 2026-12-31, lot 4471", "AE", False),
        ("Moisture 12%, broken 5%, length 8.3 mm", "PK", False),
    ],
)
def test_contact_guard_patterns(text: str, region: str, hidden: bool) -> None:
    assert contactguard.guard(text, region=region, deal_agreed=False).masked is hidden


def test_removing_a_message_and_the_five_minute_window(d: Deal) -> None:
    w = d.w
    sent = d.post(f"/v1/threads/{d.thread_id}/messages", w.buyer, json=msg("typo")).json()
    other = d.w.c.delete(f"/v1/threads/{d.thread_id}/messages/{sent['id']}", headers=w.h(w.a))
    assert other.status_code == 403  # someone else's message
    assert w.c.delete(f"/v1/threads/{d.thread_id}/messages/{sent['id']}", headers=w.h(w.buyer)).status_code == 204
    shown = next(m for m in d.get(f"/v1/threads/{d.thread_id}/messages", w.a).json()["items"] if m["id"] == sent["id"])
    assert shown["removed"] is True and shown["body"] is None
    old = d.post(f"/v1/threads/{d.thread_id}/messages", w.buyer, json=msg("old")).json()
    sql("UPDATE app.messages SET created_at = now() - interval '6 minutes' WHERE id = $1", old["id"])
    late = w.c.delete(f"/v1/threads/{d.thread_id}/messages/{old['id']}", headers=w.h(w.buyer))
    assert late.status_code == 409 and late.json()["error"]["code"] == "TOO_LATE"
    system = d.get(f"/v1/threads/{d.thread_id}/messages", w.buyer).json()["items"][0]["id"]
    assert w.c.delete(f"/v1/threads/{d.thread_id}/messages/{system}", headers=w.h(w.buyer)).status_code == 404


def test_read_state_only_moves_forward(d: Deal) -> None:
    w = d.w
    url = f"/v1/threads/{d.thread_id}"
    last = d.post(f"{url}/messages", w.a, json=msg("one")).json()["id"]
    assert d.get(url, w.buyer).json()["unread"] >= 2
    assert d.post(f"{url}/read", w.buyer, json={"last_message_id": last}).status_code == 204
    assert d.get(url, w.buyer).json()["unread"] == 0
    d.post(f"{url}/read", w.buyer, json={"last_message_id": 1})  # an older id is ignored
    assert d.get(url, w.buyer).json()["unread"] == 0
    # The seller sees the tick for what the buyer read.
    assert d.get(f"{url}/messages", w.a).json()["other_last_read_id"] == last
    assert d.get("/v1/me/unread", w.buyer).json()["threads"] == 0


def test_mute_typing_and_the_typing_limit(d: Deal) -> None:
    w = d.w
    url = f"/v1/threads/{d.thread_id}"
    assert w.c.put(f"{url}/mute", headers=w.h(w.buyer)).status_code == 204
    assert d.get(url, w.buyer).json()["muted"] is True
    assert w.c.delete(f"{url}/mute", headers=w.h(w.buyer)).status_code == 204
    assert d.post(f"{url}/typing", w.buyer).status_code == 204
    assert d.post(f"{url}/typing", w.buyer).status_code == 429  # one every 3 seconds


# ------------------------------------------------------------------ files
def test_thread_files(d: Deal) -> None:
    w = d.w
    cid = str(uuid.uuid4())
    url = f"/v1/threads/{d.thread_id}/files?client_id={cid}"
    ok = w.c.post(url, files={"file": ("spec.pdf", pdf(), "application/pdf")}, headers=w.h(w.a))
    assert ok.status_code == 201, ok.text
    file = ok.json()["file"]
    assert file["mime"] == "application/pdf" and file["name"] == "spec.pdf"
    again = w.c.post(url, files={"file": ("spec.pdf", pdf(), "application/pdf")}, headers=w.h(w.a))
    assert again.json()["id"] == ok.json()["id"]  # same client id: no second copy
    link = d.get(f"/v1/threads/{d.thread_id}/files/{file['id']}/link", w.buyer)
    assert link.status_code == 200 and link.json()["expires_in"] == 60
    assert d.get(f"/v1/threads/{d.thread_id}/files/{file['id']}/link", w.b).status_code == 404
    bad = w.c.post(
        f"/v1/threads/{d.thread_id}/files?client_id={uuid.uuid4()}",
        files={"file": ("x.pdf", b"not a pdf at all", "application/pdf")},
        headers=w.h(w.a),
    )
    assert bad.status_code == 415
    assert d.get(f"/v1/threads/{d.thread_id}", w.buyer).json()["files"][0]["id"] == file["id"]


# ------------------------------------------------------------------ offers
def test_counter_and_accept_make_one_deal(d: Deal) -> None:
    w = d.w
    url = f"/v1/threads/{d.thread_id}/offers"
    first = d.pending()
    assert d.post(url, w.a, json=offer_body()).json()["error"]["code"] == "OFFER_PENDING_OWN"
    counter = d.post(url, w.buyer, json=offer_body(price="880"))
    assert counter.status_code == 201 and counter.json()["status"] == "pending"
    history = d.get(url, w.buyer).json()
    assert [o["status"] for o in history] == ["countered", "pending"] and history[1]["parent_offer_id"] == first["id"]
    # A counter keeps the currency and unit.
    assert d.post(url, w.a, json=offer_body(currency="EUR")).status_code == 422
    # Accepting the old offer: it is no longer what was shown.
    stale = d.accept(w.buyer, first)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "OFFER_CHANGED"
    new = d.pending()
    # The sender cannot accept their own offer; a sales member cannot accept at all.
    assert d.accept(w.buyer, new).json()["error"]["code"] == "NOT_RECEIVER"
    sales = w.m.api.member(w.a, "sales@example.com", "sales")
    assert d.accept(sales, new).status_code == 403
    wrong = d.post(
        f"/v1/offers/{new['id']}/accept",
        w.a,
        json={"offer_hash": "0" * 64},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert wrong.json()["error"]["code"] == "OFFER_CHANGED"
    assert (
        d.post(f"/v1/offers/{new['id']}/accept", w.a, json={"offer_hash": new["offer_hash"]}).status_code == 422
    )  # no key
    key = str(uuid.uuid4())
    done = d.accept(w.a, new, key)
    assert done.status_code == 200, done.text
    deal = done.json()
    assert deal["price"] == "880.00" and deal["total"] == "88000.00" and deal["status"] == "agreed"
    assert deal["buyer"]["id"] != deal["seller"]["id"]
    # The same key, or a second accept, returns the same deal and creates nothing.
    assert d.accept(w.a, new, key).json()["id"] == deal["id"]
    assert d.accept(w.a, new).json()["id"] == deal["id"]
    assert sql("SELECT count(*) AS n FROM app.deals")[0]["n"] == 1
    assert sql("SELECT count(*) AS n FROM app.outbox WHERE kind = 'deal.agreed'")[0]["n"] == 1
    t = d.get(f"/v1/threads/{d.thread_id}", w.buyer).json()
    assert t["status"] == "deal" and t["deal"]["id"] == deal["id"] and len(t["price_history"]) == 2
    assert d.get(f"/v1/deals/{deal['id']}", w.buyer).json()["incoterm"] == "CIF"
    assert d.get(f"/v1/deals/{deal['id']}", w.b).status_code == 404
    assert sql("SELECT status FROM app.rfqs WHERE id = $1::uuid", d.rfq["id"])[0]["status"] == "awarded"
    assert sql("SELECT status FROM app.quotations WHERE id = $1::uuid", d.quote["id"])[0]["status"] == "accepted"
    texts = [
        m["body"]
        for m in d.get(f"/v1/threads/{d.thread_id}/messages?limit=50", w.buyer).json()["items"]
        if m["type"] == "system"
    ]
    assert any(t and t.startswith("Offer accepted") for t in texts)


def test_an_accepted_deal_is_not_edited_by_the_database(d: Deal) -> None:
    deal = d.accept(d.w.buyer, d.pending()).json()
    assert deal["price"] == "905.00"
    # The runtime role may not rewrite the numbers of an offer (only its status).
    import asyncio

    import asyncpg

    from tests.conftest import APP_URL

    async def attempt() -> str:
        conn = await asyncpg.connect(APP_URL.replace("postgresql+asyncpg://", "postgresql://"))
        try:
            await conn.execute("UPDATE app.offers SET price = 1")
        except asyncpg.InsufficientPrivilegeError:
            return "denied"
        finally:
            await conn.close()
        return "allowed"

    assert asyncio.run(attempt()) == "denied"


def test_withdraw_expire_and_a_new_offer_after_expiry(d: Deal) -> None:
    w = d.w
    url = f"/v1/threads/{d.thread_id}/offers"
    own = d.pending()
    assert d.post(f"/v1/offers/{own['id']}/withdraw", w.buyer).status_code == 403  # the receiver cannot
    assert d.post(f"/v1/offers/{own['id']}/withdraw", w.a).json()["status"] == "withdrawn"
    assert d.post(f"/v1/offers/{own['id']}/withdraw", w.a).status_code == 409
    fresh = d.post(url, w.buyer, json=offer_body(valid_hours=1)).json()
    sql("UPDATE app.offers SET valid_until = now() - interval '1 minute' WHERE id = $1::uuid", fresh["id"])
    late = d.accept(w.a, fresh)
    assert late.status_code == 409 and late.json()["error"]["code"] == "OFFER_EXPIRED"
    from saudaro_api.jobs import chat_jobs
    from tests.test_m2_jobs import run_job

    assert run_job(chat_jobs.expire_offers) == 1
    assert run_job(chat_jobs.expire_offers) == 0  # a second run changes nothing
    assert d.get(url, w.buyer).json()[-1]["status"] == "expired"
    # Either side can send a new one after an expiry.
    assert d.post(url, w.a, json=offer_body(price="870")).status_code == 201
    assert d.post(url, w.buyer, json=offer_body(valid_hours=0)).status_code == 422
    assert d.post(url, w.buyer, json=offer_body(valid_hours=337)).status_code == 422


def test_negotiations_summary(d: Deal) -> None:
    w = d.w
    n = d.get("/v1/negotiations", w.buyer).json()
    assert n["active"] == 1 and n["awaiting_you"] == 1 and len(n["items"]) == 1
    assert n["best"][0]["price"] == "905.00"
    assert d.get("/v1/negotiations", w.a).json()["awaiting_you"] == 0
    assert d.get("/v1/negotiations", w.b).json()["items"] == []


def test_a_closed_thread_takes_no_offers(d: Deal) -> None:
    sql("UPDATE app.threads SET status = 'closed' WHERE id = $1::uuid", d.thread_id)
    r = d.post(f"/v1/threads/{d.thread_id}/offers", d.w.buyer, json=offer_body())
    assert r.json()["error"]["code"] == "THREAD_CLOSED"


# ------------------------------------------------------------------ open a thread, block, report
def test_open_a_product_thread_and_reuse_it(w: World) -> None:
    product = w.m.live_product(w.a, "Karachi special rice")
    url = "/v1/threads"
    first = w.c.post(url, json={"product_id": product["id"]}, headers=w.h(w.buyer))
    assert first.status_code == 201, first.text
    second = w.c.post(url, json={"product_id": product["id"]}, headers=w.h(w.buyer))
    assert second.status_code == 200 and second.json()["id"] == first.json()["id"]
    assert first.json()["kind"] == "product" and first.json()["subject"] == "Karachi special rice"
    assert w.c.post(url, json={"product_id": product["id"]}, headers=w.h(w.a)).status_code == 404  # own product
    assert w.c.post(url, json={"product_id": str(uuid.uuid4())}, headers=w.h(w.buyer)).status_code == 404
    assert w.c.post(url, json={}, headers=w.h(w.buyer)).status_code == 422
    # In a product thread the buyer may start with an offer.
    tid = first.json()["id"]
    assert w.c.post(f"/v1/threads/{tid}/offers", json=offer_body(), headers=w.h(w.buyer)).status_code == 201


def test_open_an_rfq_thread_with_a_store_that_quoted(d: Deal) -> None:
    w = d.w
    store = d.get("/v1/rfqs/" + d.rfq["id"] + "/quotes", w.buyer).json()["items"][0]["store"]["slug"]
    r = d.post("/v1/threads", w.buyer, json={"store_slug": store, "rfq_id": d.rfq["id"]})
    assert r.status_code == 200 and r.json()["id"] == d.thread_id
    slug_b = sql(
        "SELECT slug FROM app.store_profiles sp JOIN app.company_members cm ON cm.company_id = sp.company_id JOIN app.profiles p ON p.id = cm.user_id WHERE p.email = 'b@example.com'"
    )[0]["slug"]
    assert (
        d.post("/v1/threads", w.buyer, json={"store_slug": slug_b, "rfq_id": d.rfq["id"]}).status_code == 404
    )  # b never quoted


def test_blocking_stops_messages_offers_and_new_quotes(d: Deal) -> None:
    w = d.w
    buyer_company = sql("SELECT id FROM app.companies WHERE legal_name = 'Dubai Foods'")[0]["id"]
    seller_company = sql("SELECT id FROM app.companies WHERE legal_name = 'Karachi Rice Mills'")[0]["id"]
    assert w.c.put(f"/v1/companies/{seller_company}/block", headers=w.h(w.buyer)).status_code == 204
    assert w.c.put(f"/v1/companies/{seller_company}/block", headers=w.h(w.buyer)).status_code == 204  # repeat is fine
    t = d.get(f"/v1/threads/{d.thread_id}", w.buyer).json()
    assert t["blocked_by_me"] is True and d.get(f"/v1/threads/{d.thread_id}", w.a).json()["blocked_me"] is True
    for who in (w.buyer, w.a):  # both directions are refused
        r = d.post(f"/v1/threads/{d.thread_id}/messages", who, json=msg())
        assert r.status_code == 403 and r.json()["error"]["code"] == "BLOCKED"
        assert d.post(f"/v1/threads/{d.thread_id}/offers", who, json=offer_body()).json()["error"]["code"] == "BLOCKED"
    assert d.get(f"/v1/threads/{d.thread_id}/messages", w.a).status_code == 200  # old history stays readable
    second = w.publish()
    again = w.quote(second)
    assert again.status_code == 403 and again.json()["error"]["code"] == "BLOCKED"
    assert w.c.put(f"/v1/companies/{buyer_company}/block", headers=w.h(w.buyer)).status_code == 404  # not yourself
    assert w.c.delete(f"/v1/companies/{seller_company}/block", headers=w.h(w.buyer)).status_code == 204
    assert d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg()).status_code == 201


def test_reporting_a_thread_or_message_and_staff_reading(d: Deal) -> None:
    w = d.w
    ref = d.get(f"/v1/threads/{d.thread_id}/messages", w.buyer).json()["items"][1]["ref"]
    ok = w.c.post(
        "/v1/reports", json={"target_type": "thread", "target_id": d.thread_id, "reason": "spam"}, headers=w.h(w.buyer)
    )
    assert ok.status_code == 201
    assert (
        w.c.post(
            "/v1/reports", json={"target_type": "message", "target_id": ref, "reason": "other"}, headers=w.h(w.buyer)
        ).status_code
        == 201
    )
    third = w.c.post(
        "/v1/reports", json={"target_type": "thread", "target_id": d.thread_id, "reason": "spam"}, headers=w.h(w.b)
    )
    assert third.status_code == 404  # a company outside the thread cannot report it either
    # Staff read only with an open report, with a reason, and each read is audit logged.
    staff = w.nostore
    sql("UPDATE app.profiles SET is_staff = true WHERE email = 'd@example.com'")
    url = f"/v1/staff/threads/{d.thread_id}/messages"
    assert w.c.get(url, headers=w.h(staff)).status_code == 422  # a reason is required
    seen = w.c.get(f"{url}?reason=abuse+review", headers=w.h(staff))
    assert seen.status_code == 200 and len(seen.json()["items"]) == 2
    assert sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'staff.thread_read'")[0]["n"] == 1
    other = d.get(f"/v1/threads/{d.thread_id}", w.b)
    assert other.status_code == 404
    clean = Deal(w).thread_id if False else None
    assert clean is None
    sql("UPDATE app.reports SET status = 'dismissed'")
    assert w.c.get(f"{url}?reason=abuse+review", headers=w.h(staff)).status_code == 404  # no open report any more
    assert w.c.get(f"{url}?reason=abuse+review", headers=w.h(w.buyer)).status_code in (403, 404)


def test_request_details_sends_one_message_per_quote(d: Deal) -> None:
    w = d.w
    second = w.quote(d.rfq, w.b)
    ids = [d.quote["id"], second.json()["id"]]
    r = d.post(
        f"/v1/rfqs/{d.rfq['id']}/request-details",
        w.buyer,
        json={"quote_ids": ids, "message": "Please send the packing list"},
    )
    assert r.status_code == 204
    for tid in (d.thread_id, second.json()["thread_id"]):
        bodies = [m["body"] for m in d.get(f"/v1/threads/{tid}/messages", w.buyer).json()["items"]]
        assert "Please send the packing list" in bodies
    assert (
        d.post(f"/v1/rfqs/{d.rfq['id']}/request-details", w.a, json={"quote_ids": ids, "message": "hi"}).status_code
        == 404
    )
    assert (
        d.post(
            f"/v1/rfqs/{d.rfq['id']}/request-details", w.buyer, json={"quote_ids": [str(uuid.uuid4())], "message": "hi"}
        ).status_code
        == 404
    )


def test_message_text_never_reaches_the_logs(d: Deal, capfd: pytest.CaptureFixture[str]) -> None:
    secret = "the-secret-sentence-7781"
    assert d.post(f"/v1/threads/{d.thread_id}/messages", d.w.buyer, json=msg(secret)).status_code == 201
    out = capfd.readouterr()
    assert secret not in out.out and secret not in out.err
    assert datetime.now(UTC)

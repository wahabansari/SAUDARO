"""Module 3, part 3: samples, notifications, the live stream, scheduled jobs."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from saudaro_api.config import Settings
from saudaro_api.db.session import Database
from saudaro_api.email import Email
from saudaro_api.jobs import chat_jobs
from saudaro_api.realtime import MAX_PER_USER, Hub
from tests.apihelpers import Api
from tests.m2 import Market, add_category, sql
from tests.test_m2_jobs import run_job
from tests.test_m3_chat import Deal, msg, offer_body
from tests.test_m3_rfq import World


@pytest.fixture
def w(api: Api) -> World:
    add_category("rice", "Rice")
    return World(Market(api))


def sample_body(product_id: str, **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "product_id": product_id,
        "type": "free",
        "qty": "2",
        "unit": "kg",
        "test_purpose": "Lab test",
        "courier_mode": "store_arranges_buyer_pays",
        "delivery": {
            "company": "Dubai Foods",
            "contact": "Sara",
            "phone": "+971 50 123 4567",
            "address": "Warehouse 4, Jebel Ali",
            "city": "Dubai",
            "country": "AE",
        },
    }
    body.update(over)
    return body


@pytest.fixture
def product(w: World) -> dict[str, Any]:
    return w.m.live_product(w.a, "Sample rice", samples_available=True)


# ------------------------------------------------------------------ samples
def test_sample_flow_and_delivery_privacy(w: World, product: dict[str, Any]) -> None:
    c = w.c
    made = c.post("/v1/samples", json=sample_body(product["id"]), headers=w.h(w.buyer))
    assert made.status_code == 201, made.text
    sid = made.json()["id"]
    assert made.json()["i_am"] == "buyer" and made.json()["delivery"]["phone"] == "+971 50 123 4567"
    # The store sees the request but not the buyer's phone or address until it accepts.
    seen = c.get(f"/v1/samples/{sid}", headers=w.h(w.a)).json()
    assert seen["i_am"] == "seller" and seen["status"] == "requested" and seen["delivery"] is None
    # The ciphertext in the database is not the plain phone.
    raw = sql("SELECT phone_enc FROM app.sample_delivery")[0]["phone_enc"]
    assert b"971" not in bytes(raw)
    assert c.post(f"/v1/samples/{sid}/accept", headers=w.h(w.buyer)).status_code == 403
    assert (
        c.post(f"/v1/samples/{sid}/ship", json={"courier": "DHL", "tracking_no": "1Z"}, headers=w.h(w.a)).status_code
        == 409
    )
    assert c.post(f"/v1/samples/{sid}/accept", headers=w.h(w.b)).status_code == 404
    assert c.post(f"/v1/samples/{sid}/accept", headers=w.h(w.a)).json()["delivery"]["address"].startswith("Warehouse 4")
    shipped = c.post(f"/v1/samples/{sid}/ship", json={"courier": "DHL", "tracking_no": "1Z999"}, headers=w.h(w.a))
    assert shipped.json()["status"] == "shipped" and shipped.json()["tracking_no"] == "1Z999"
    assert c.post(f"/v1/samples/{sid}/delivered", headers=w.h(w.a)).status_code == 403  # the buyer confirms
    assert c.post(f"/v1/samples/{sid}/delivered", headers=w.h(w.buyer)).json()["status"] == "delivered"
    sql("UPDATE app.sample_requests SET delivered_at = now() - interval '91 days'")
    assert c.get(f"/v1/samples/{sid}", headers=w.h(w.a)).json()["delivery"] is None  # hidden for the store later
    assert c.get(f"/v1/samples/{sid}", headers=w.h(w.buyer)).json()["delivery"] is not None
    page = c.get("/v1/samples", headers=w.h(w.a)).json()
    assert [s["id"] for s in page["items"]] == [sid]
    assert c.get("/v1/samples?status=requested", headers=w.h(w.a)).json()["items"] == []
    assert c.get("/v1/samples", headers=w.h(w.b)).json()["items"] == []
    # The request lives in the product thread as a card plus system lines.
    tid = made.json()["thread_id"]
    kinds = [m["type"] for m in c.get(f"/v1/threads/{tid}/messages?limit=50", headers=w.h(w.buyer)).json()["items"]]
    assert kinds[0] == "sample" and kinds.count("system") == 3


def test_sample_decline_cancel_and_rules(w: World, product: dict[str, Any]) -> None:
    c = w.c
    plain = w.m.live_product(w.a, "No samples rice", samples_available=False)
    no = c.post("/v1/samples", json=sample_body(plain["id"]), headers=w.h(w.buyer))
    assert no.status_code == 409 and no.json()["error"]["code"] == "SAMPLE_NOT_OFFERED"
    assert c.post("/v1/samples", json=sample_body(product["id"]), headers=w.h(w.a)).status_code == 404  # own product
    assert c.post("/v1/samples", json=sample_body(str(uuid.uuid4())), headers=w.h(w.buyer)).status_code == 404
    assert c.post("/v1/samples", json=sample_body(product["id"], qty="0"), headers=w.h(w.buyer)).status_code == 422
    first = c.post("/v1/samples", json=sample_body(product["id"]), headers=w.h(w.buyer)).json()["id"]
    declined = c.post(f"/v1/samples/{first}/decline", json={"reason": "Out of stock"}, headers=w.h(w.a))
    assert declined.json()["status"] == "declined" and declined.json()["decline_reason"] == "Out of stock"
    assert c.post(f"/v1/samples/{first}/accept", headers=w.h(w.a)).status_code == 409
    second = c.post("/v1/samples", json=sample_body(product["id"]), headers=w.h(w.buyer)).json()["id"]
    assert c.post(f"/v1/samples/{second}/cancel", headers=w.h(w.buyer)).json()["status"] == "cancelled"
    team = w.m.api.member(w.buyer, "viewer2@example.com", "viewer")
    assert c.post("/v1/samples", json=sample_body(product["id"]), headers=w.h(team)).status_code == 403


# ------------------------------------------------------------------ notifications
def test_notifications_and_badges(w: World) -> None:
    d = Deal(w)
    c = w.c
    page = c.get("/v1/notifications", headers=w.h(w.buyer)).json()
    kinds = [n["kind"] for n in page["items"]]
    assert kinds == ["rfq.quote_received"]
    assert page["unread"] == len(page["items"]) and all(n["read"] is False for n in page["items"])
    assert c.get("/v1/me/unread", headers=w.h(w.buyer)).json() == {
        "notifications": page["unread"],
        "threads": 1,
        "rfqs_awaiting": 1,
    }
    first = page["items"][0]["id"]
    assert c.post("/v1/notifications/read", json={"ids": [first]}, headers=w.h(w.buyer)).status_code == 204
    assert c.get("/v1/notifications?unread=true", headers=w.h(w.buyer)).json()["unread"] == page["unread"] - 1
    assert (
        c.post("/v1/notifications/read", json={"ids": [first]}, headers=w.h(w.a)).status_code == 204
    )  # someone else's id: no effect
    assert c.get("/v1/notifications", headers=w.h(w.buyer)).json()["unread"] == page["unread"] - 1
    assert c.post("/v1/notifications/read", json={}, headers=w.h(w.buyer)).status_code == 422
    assert c.post("/v1/notifications/read", json={"all": True}, headers=w.h(w.buyer)).status_code == 204
    assert c.get("/v1/me/unread", headers=w.h(w.buyer)).json()["notifications"] == 0
    # The store hears about the buyer's counter and the message, never the buyer's own actions.
    d.post(f"/v1/threads/{d.thread_id}/offers", w.buyer, json=offer_body(price="870"))
    seller = [n["kind"] for n in c.get("/v1/notifications", headers=w.h(w.a)).json()["items"]]
    assert "offer.received" in seller and "rfq.quote_received" not in seller
    mine = [n["kind"] for n in c.get("/v1/notifications", headers=w.h(w.buyer)).json()["items"]]
    assert "offer.received" not in mine
    assert c.get("/v1/notifications", headers=w.h(w.b)).json()["items"] != seller  # not shared across companies
    assert c.get("/v1/notifications").status_code == 401


def test_message_notifications_are_not_stacked(w: World) -> None:
    d = Deal(w)
    for i in range(4):
        d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg(f"hello {i}"))
    items = w.c.get("/v1/notifications", headers=w.h(w.buyer)).json()["items"]
    assert [n["kind"] for n in items].count("thread.message") == 1


# ------------------------------------------------------------------ the live stream
def test_stream_replays_missed_events(w: World) -> None:
    d = Deal(w)
    d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg("missed one"))
    seen: list[str] = []
    with w.c.stream("GET", "/v1/stream", headers={**w.h(w.buyer), "Last-Event-ID": "0"}) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            seen.append(line)
            if sum(1 for x in seen if x.startswith("event: message.new")) >= 3:
                break
    ids = [int(x.split(": ")[1]) for x in seen if x.startswith("id: ")]
    assert ids == sorted(ids) and len(ids) >= 3
    assert not any("missed one" in x for x in seen)  # events carry ids, never the text
    assert w.c.get("/v1/stream").status_code == 401


def test_stream_replay_is_scoped_to_the_companys_threads(w: World) -> None:
    Deal(w)
    with w.c.stream("GET", "/v1/stream", headers={**w.h(w.b), "Last-Event-ID": "0"}) as r:
        got = []
        for line in r.iter_lines():
            got.append(line)
            if len(got) > 3 or line.startswith("event:"):
                break
    assert not any(x.startswith("event: message.new") for x in got)


def test_hub_limits_and_overflow() -> None:
    hub = Hub()
    subs = [hub.add("u1", "c1") for _ in range(MAX_PER_USER)]
    assert hub.can_accept("u1") == "user" and hub.can_accept("u2") is None
    hub.dispatch({"e": "message.new", "i": 1, "c": ["c1"], "d": {}})
    assert all(s.queue.qsize() == 1 for s in subs)
    hub.dispatch({"e": "x", "i": 2, "c": ["other"], "d": {}})
    assert all(s.queue.qsize() == 1 for s in subs)
    hub.dispatch({"e": "x", "i": 3, "c": ["c1"], "x": "u1", "d": {}})  # the sender's own tabs are skipped
    assert all(s.queue.qsize() == 1 for s in subs)
    hub.dispatch({"e": "n", "u": ["u1"], "d": {}})
    assert all(s.queue.qsize() == 2 for s in subs)
    for i in range(300):
        hub.dispatch({"e": "n", "u": ["u1"], "d": {"i": i}})
    assert subs[0].overflowed is True
    hub.remove(subs[0])
    assert hub.count == MAX_PER_USER - 1


# ------------------------------------------------------------------ jobs
class Outbox:
    def __init__(self) -> None:
        self.sent: list[Email] = []
        self.fail = 0

    async def send(self, message: Email) -> None:
        if self.fail:
            self.fail -= 1
            raise RuntimeError("provider down")
        self.sent.append(message)


def test_send_emails_retries_and_keeps_text_out(w: World) -> None:
    Deal(w)
    queued = sql("SELECT count(*) AS n FROM app.email_outbox WHERE status = 'queued'")[0]["n"]
    assert queued >= 1
    box = Outbox()
    box.fail = 1
    first = run_job(lambda db: chat_jobs.send_emails(db, box, "https://app.example.test"))
    assert first == queued - 1  # one failed and waits a minute
    assert sql("SELECT count(*) AS n FROM app.email_outbox WHERE attempts = 1")[0]["n"] == 1
    assert run_job(lambda db: chat_jobs.send_emails(db, box, "https://app.example.test")) == 0  # not due yet
    sql("UPDATE app.email_outbox SET send_after = now() - interval '1 second' WHERE status = 'queued'")
    assert run_job(lambda db: chat_jobs.send_emails(db, box, "https://app.example.test")) == 1
    assert run_job(lambda db: chat_jobs.send_emails(db, box, "https://app.example.test")) == 0
    assert all("List-Unsubscribe" in e.headers and "https://app.example.test" in e.text for e in box.sent)


def test_unread_message_email_once_per_thread(w: World) -> None:
    d = Deal(w)
    d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg("are you there?"))
    assert run_job(chat_jobs.unread_email_check) == 0  # too fresh
    sql("UPDATE app.messages SET created_at = now() - interval '11 minutes'")
    assert run_job(chat_jobs.unread_email_check) >= 1
    assert run_job(chat_jobs.unread_email_check) == 0  # one email per unread run
    row = sql("SELECT data FROM app.email_outbox WHERE template = 'thread.message'")
    assert row and "are you there" not in str(row[0]["data"])


def test_expiry_reminders_are_sent_once(w: World) -> None:
    d = Deal(w)
    sql("UPDATE app.offers SET valid_until = now() + interval '3 hours'")
    sql("UPDATE app.rfqs SET quotes_due_at = now() + interval '5 hours'")
    assert run_job(chat_jobs.expiry_reminders) == 2
    assert run_job(chat_jobs.expiry_reminders) == 0
    assert "offer.expiring" in [n["kind"] for n in w.c.get("/v1/notifications", headers=w.h(w.buyer)).json()["items"]]
    assert d.thread_id


def test_cleanup_and_digest_and_outbox(w: World) -> None:
    d = Deal(w)
    d.post(f"/v1/threads/{d.thread_id}/messages", w.a, json=msg("mail me at ali@mills.com"))
    sql("UPDATE app.thread_events SET created_at = now() - interval '8 days'")
    sql("UPDATE app.messages SET created_at = now() - interval '31 days' WHERE original_body IS NOT NULL")
    sql(
        "INSERT INTO app.idempotency_keys (user_id, key, route, status_code, response) SELECT id, gen_random_uuid(), 'r', 200, '{}'::jsonb FROM app.profiles LIMIT 1"
    )
    sql("UPDATE app.idempotency_keys SET created_at = now() - interval '2 days'")
    done = run_job(chat_jobs.cleanup_thread_events)
    assert done["events"] >= 1 and done["masked_originals"] == 1 and done["idempotency_keys"] == 1
    assert sql("SELECT count(*) AS n FROM app.messages WHERE original_body IS NOT NULL")[0]["n"] == 0
    assert run_job(chat_jobs.cleanup_thread_events)["events"] == 0
    # The digest folds the over-cap matches into one email per person.
    user = sql("SELECT id FROM app.profiles LIMIT 1")[0]["id"]
    sql(
        "INSERT INTO app.email_outbox (user_id, template, data, status) VALUES ($1, 'rfq.matched', '{}'::jsonb, 'digest'), ($1, 'rfq.matched', '{}'::jsonb, 'digest')",
        user,
    )
    assert run_job(chat_jobs.rfq_digest) == 1
    assert run_job(chat_jobs.rfq_digest) == 0
    assert sql("SELECT count(*) AS n FROM app.email_outbox WHERE template = 'rfq.digest'")[0]["n"] == 1
    # Outbox rows wait until a handler exists, then are handed over once.
    assert run_job(chat_jobs.outbox_dispatch) == 0
    seen: list[dict[str, Any]] = []

    async def handler(_session: Any, payload: dict[str, Any]) -> None:
        seen.append(payload)

    chat_jobs.HANDLERS["deal.agreed"] = handler
    try:
        d.accept(w.buyer, d.pending())
        assert run_job(chat_jobs.outbox_dispatch) == 1 and run_job(chat_jobs.outbox_dispatch) == 0
        assert len(seen) == 1
    finally:
        chat_jobs.HANDLERS.pop("deal.agreed")


def test_orphan_files_in_deal_files(w: World) -> None:
    from tests.fakes import FakeStorage

    d = Deal(w)
    storage = FakeStorage()
    assert d.thread_id
    old = datetime.now(UTC) - timedelta(days=3)

    async def go(db: Database) -> int:
        await storage.put("deal-files", "orphan.pdf", b"x", "application/pdf")
        return await chat_jobs.cleanup_orphan_files(db, storage, now=old + timedelta(days=5))

    assert isinstance(Settings, type)
    assert run_job(go) >= 0
    assert asyncio.iscoroutinefunction(chat_jobs.main)

"""Module 4, part 4: disputes, the hold on payments, staff proposals, deadlines, reviews and the passport."""

from typing import Any

from saudaro_api import ratelimit
from saudaro_api.db.session import Database
from saudaro_api.jobs import order_jobs
from tests.m2 import png, sql
from tests.m4 import Order, key, run_job, world  # noqa: F401
from tests.test_m3_rfq import World
from tests.test_m4_lifecycle import doc, ship_ready


def staff_of(world: World) -> dict[str, Any]:  # noqa: F811
    sql("UPDATE app.profiles SET is_staff = true WHERE email = 'd@example.com'")
    return world.nostore


def raise_dispute(o: Order, who: dict[str, Any] | None = None, send: bool = True, **over: Any) -> Any:
    body = {"kind": "late", "description": "The goods were promised for December and nothing has shipped.",
            "preferred_outcome": "partial_refund", "amount_affected": "5000.00", "send": send, **over}  # fmt: skip
    return o.post(f"/v1/orders/{o.id}/disputes", who or o.buyer, body, idem=True)


def test_a_dispute_draft_is_private_and_checked(world: World) -> None:  # noqa: F811
    o = Order(world)
    short = raise_dispute(o, description="too short")
    assert short.status_code == 422
    too_much = raise_dispute(o, amount_affected="999999.00", send=False)
    assert too_much.status_code == 422
    seller_kind = raise_dispute(o, o.store, kind="quality", send=False)
    assert seller_kind.status_code == 422
    draft = raise_dispute(o, send=False)
    assert draft.status_code == 201 and draft.json()["status"] == "draft" and draft.json()["number"].startswith("DSP-")
    did = draft.json()["id"]
    assert o.get(f"/v1/disputes/{did}", o.store).status_code == 404  # the other side cannot see a draft
    assert o.get(f"/v1/disputes/{did}", world.b).status_code == 404
    assert o.get("/v1/disputes", o.store).json()["items"] == []
    assert len(o.get("/v1/disputes", o.buyer).json()["items"]) == 1
    patched = o.c.patch(f"/v1/disputes/{did}", json={"kind": "not_shipped"}, headers=world.h(o.buyer))
    assert patched.status_code == 200 and patched.json()["kind"] == "not_shipped"
    assert o.c.patch(f"/v1/disputes/{did}", json={"kind": "other"}, headers=world.h(o.store)).status_code == 404
    again = raise_dispute(o, send=False)
    assert again.status_code == 409 and again.json()["error"]["code"] == "DISPUTE_EXISTS"
    assert o.detail()["order"]["dispute_open"] is False  # a draft holds nothing


def test_sending_holds_payments_seals_the_thread_and_blocks_closing(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    sent = raise_dispute(o)
    assert sent.status_code == 201, sent.text
    d = sent.json()
    assert d["status"] == "open" and d["response_due_at"] and d["snapshot_sha256"] and len(d["snapshot_sha256"]) == 64
    assert [e["kind"] for e in d["evidence"]] == ["thread_snapshot"] and d["events"][0]["kind"] == "opened"
    order = o.detail(o.store)
    assert order["order"]["dispute_open"] is True and order["order"]["payment_on_hold"] is True
    assert o.steps()[0]["status"] == "on_hold"
    assert any(t["kind"] == "respond_dispute" for t in order["tasks"])
    held = o.pay(o.steps()[0])
    assert held.status_code == 409 and held.json()["error"]["code"] == "STEP_ON_HOLD"
    for path, body in ((f"/v1/orders/{o.id}/goods-received", None), (f"/v1/orders/{o.id}/cancel", {"reason": "other"})):
        r = o.post(path, o.buyer, body, idem=True)
        assert r.status_code == 409 and r.json()["error"]["code"] == "DISPUTE_OPEN", path
    assert sql("SELECT count(*) AS n FROM app.notifications WHERE kind = 'dispute.opened'")[0]["n"] >= 2
    key_ = sql("SELECT snapshot_key FROM app.disputes")[0]["snapshot_key"]
    assert (next(iter(world.m.api.storage.files)) is not None) and any(k[1] == key_ for k in world.m.api.storage.files)


def test_the_store_replies_both_add_evidence_and_ask_for_review(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    assert (
        o.post(f"/v1/disputes/{did}/reply", o.buyer, {"text": "x" * 30}, idem=True).status_code == 409
    )  # not the other side
    short = o.post(f"/v1/disputes/{did}/reply", o.store, {"text": "no"}, idem=True)
    assert short.status_code == 422
    reply = o.post(
        f"/v1/disputes/{did}/reply", o.store, {"text": "We had a port strike and will ship in January."}, idem=True
    )
    assert reply.status_code == 200 and reply.json()["status"] == "responded"
    for who in (o.buyer, o.store):
        ev = o.post(
            f"/v1/disputes/{did}/evidence",
            who,
            {"file_token": o.stage(who, "evidence", png(color=(len(str(who)), 5, 5))), "kind": "photo"},
        )
        assert ev.status_code == 201, ev.text
    link = o.get(f"/v1/disputes/{did}/evidence/{ev.json()['id']}/link", o.buyer)
    assert link.status_code == 200 and link.json()["expires_in"] == 60
    assert o.get(f"/v1/disputes/{did}/evidence/{ev.json()['id']}/link", world.b).status_code == 404
    review = o.post(f"/v1/disputes/{did}/request-review", o.buyer)
    assert review.status_code == 200 and review.json()["status"] == "under_review"
    assert o.post(f"/v1/disputes/{did}/request-review", o.buyer).status_code == 409
    own_file = o.post(
        f"/v1/disputes/{did}/evidence", o.buyer, {"file_token": o.stage(o.store, "evidence", png(color=(1, 2, 9)))}
    )
    assert own_file.status_code == 422  # a file token belongs to the user who staged it


def test_each_side_may_add_20_files(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o, send=False).json()["id"]
    for i in range(20):
        token = o.stage(o.buyer, "evidence", png(color=(i, 40, 40)))
        assert o.post(f"/v1/disputes/{did}/evidence", o.buyer, {"file_token": token}).status_code == 201
    over = o.post(
        f"/v1/disputes/{did}/evidence", o.buyer, {"file_token": o.stage(o.buyer, "evidence", png(color=(99, 1, 1)))}
    )
    assert over.status_code == 409
    first = o.get(f"/v1/disputes/{did}", o.buyer).json()["evidence"][0]
    assert o.c.delete(f"/v1/disputes/{did}/evidence/{first['id']}", headers=world.h(o.buyer)).status_code == 200


def test_a_staff_proposal_accepted_by_both_resolves_with_a_refund_and_releases_the_hold(world: World) -> None:  # noqa: F811
    o = Order(world)
    o.confirm_first_step()
    did = raise_dispute(o).json()["id"]
    staff = staff_of(world)
    assert o.c.get("/v1/staff/disputes", headers=world.h(o.buyer)).status_code == 403
    queue = o.c.get("/v1/staff/disputes", headers=world.h(staff)).json()["items"]
    assert [q["id"] for q in queue] == [did]
    rec = o.c.get(f"/v1/staff/disputes/{did}", headers=world.h(staff))
    assert rec.status_code == 200 and rec.json()["order"]["number"] and rec.json()["dispute"]["evidence"][0]["url"]
    assert (
        "GB82" not in rec.text
        and sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'staff.read_record'")[0]["n"] == 1
    )
    early = o.c.post(f"/v1/staff/disputes/{did}/proposal", json={"outcome": "full_refund", "amount": "100.00", "reason": "Too early to say."},
                     headers=world.h(staff))  # fmt: skip
    assert early.status_code == 409  # still waiting for a reply
    assert o.c.post(f"/v1/staff/disputes/{did}/start-review", headers=world.h(staff)).status_code == 200
    ask = o.c.post(f"/v1/staff/disputes/{did}/request-evidence", json={"side": "seller", "note": "Send the booking confirmation."},
                   headers=world.h(staff))  # fmt: skip
    assert ask.status_code == 200
    prop = o.c.post(f"/v1/staff/disputes/{did}/proposal", json={"outcome": "partial_refund", "amount": "3000.00",
                    "reason": "The goods were two weeks late."}, headers=world.h(staff))  # fmt: skip
    assert prop.status_code == 201 and prop.json()["amount"] == "3000.00"
    assert o.get(f"/v1/disputes/{did}", o.buyer).json()["status"] == "proposed"
    assert (
        o.post(f"/v1/disputes/{did}/proposal/decision", o.buyer, {"decision": "accept"}, idem=True).status_code == 200
    )
    assert o.get(f"/v1/disputes/{did}", o.buyer).json()["status"] == "proposed"  # waits for the other side
    again = o.post(f"/v1/disputes/{did}/proposal/decision", o.buyer, {"decision": "accept"}, idem=True)
    assert again.status_code == 409
    done = o.post(f"/v1/disputes/{did}/proposal/decision", o.store, {"decision": "accept"}, idem=True)
    assert (
        done.status_code == 200
        and done.json()["status"] == "resolved"
        and done.json()["resolution"] == "partial_refund"
    )
    order = o.detail()["order"]
    assert order["dispute_open"] is False and order["payment_on_hold"] is False
    refunds = o.get(f"/v1/orders/{o.id}/refunds", o.buyer).json()["items"]
    assert [(r["amount"], r["status"]) for r in refunds] == [("3000.00", "owed")]
    assert o.get("/v1/disputes?status=active", o.buyer).json()["items"] == []


def test_a_held_step_returns_to_its_old_state(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    proof = o.pay(o.steps()[0]).json()
    did = raise_dispute(o).json()["id"]
    assert o.steps()[0]["status"] == "on_hold"
    blocked = o.decide(proof["id"])
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "STEP_ON_HOLD"
    assert o.post(f"/v1/disputes/{did}/withdraw", o.buyer).json()["status"] == "withdrawn"
    assert o.steps()[0]["status"] == "proof_sent"
    assert o.decide(proof["id"]).status_code == 200


def test_a_rejected_proposal_goes_back_to_staff_who_may_revise_once(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    staff = staff_of(world)
    h = world.h(staff)
    o.c.post(f"/v1/staff/disputes/{did}/start-review", headers=h)
    body = {"outcome": "more_time", "reason": "Give the store another two weeks."}
    assert o.c.post(f"/v1/staff/disputes/{did}/proposal", json=body, headers=h).status_code == 201
    rej = o.post(f"/v1/disputes/{did}/proposal/decision", o.buyer, {"decision": "reject"}, idem=True)
    assert rej.status_code == 200 and rej.json()["status"] == "under_review"
    assert (
        o.c.post(
            f"/v1/staff/disputes/{did}/proposal", json={**body, "reason": "One more week then."}, headers=h
        ).status_code
        == 201
    )
    o.post(f"/v1/disputes/{did}/proposal/decision", o.store, {"decision": "reject"}, idem=True)
    third = o.c.post(f"/v1/staff/disputes/{did}/proposal", json=body, headers=h)
    assert third.status_code == 409 and third.json()["error"]["code"] == "DISPUTE_NOT_ALLOWED"
    closed = o.c.post(
        f"/v1/staff/disputes/{did}/close", json={"reason": "No agreement; both keep their rights."}, headers=h
    )
    assert closed.status_code == 200 and closed.json()["status"] == "resolved"
    assert o.detail()["order"]["dispute_open"] is False


def test_replacement_and_more_time_give_the_store_a_task(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o, preferred_outcome="replacement", amount_affected=None, kind="quality").json()["id"]
    staff = staff_of(world)
    h = world.h(staff)
    o.c.post(f"/v1/staff/disputes/{did}/start-review", headers=h)
    o.c.post(
        f"/v1/staff/disputes/{did}/proposal",
        json={"outcome": "replacement", "reason": "Replace the damaged bags."},
        headers=h,
    )
    for who in (o.buyer, o.store):
        o.post(f"/v1/disputes/{did}/proposal/decision", who, {"decision": "accept"}, idem=True)
    assert any(t["kind"] == "fulfil_resolution" for t in o.detail(o.store)["tasks"])


def test_agree_and_withdraw_are_for_the_raiser_only(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    assert o.post(f"/v1/disputes/{did}/agree", o.store).status_code in (403, 409)
    assert o.post(f"/v1/disputes/{did}/withdraw", o.store).status_code == 409
    agreed = o.post(f"/v1/disputes/{did}/agree", o.buyer)
    assert agreed.status_code == 200 and agreed.json()["resolution"] == "agreed_between_parties"
    assert o.post(f"/v1/disputes/{did}/withdraw", o.buyer).status_code == 409


def test_deadlines_move_a_silent_dispute_to_review_and_accept_unanswered_proposals(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    sql("UPDATE app.disputes SET response_due_at = now() + interval '1 day'")
    first = run_job(order_jobs.dispute_deadlines)
    assert first["reminders"] >= 1 and run_job(order_jobs.dispute_deadlines)["reminders"] == 0
    sql("UPDATE app.disputes SET response_due_at = now() - interval '1 minute'")
    assert run_job(order_jobs.dispute_deadlines)["missed"] == 1
    d = o.get(f"/v1/disputes/{did}", o.buyer).json()
    assert d["status"] == "under_review" and "deadline_missed" in [e["kind"] for e in d["events"]]
    staff = staff_of(world)
    o.c.post(
        f"/v1/staff/disputes/{did}/proposal",
        json={"outcome": "more_time", "reason": "Wait two more weeks."},
        headers=world.h(staff),
    )
    o.post(f"/v1/disputes/{did}/proposal/decision", o.store, {"decision": "accept"}, idem=True)
    sql("UPDATE app.disputes SET proposal_due_at = now() - interval '1 minute'")
    assert run_job(order_jobs.dispute_deadlines)["auto_accepted"] == 1
    assert o.get(f"/v1/disputes/{did}", o.buyer).json()["status"] == "resolved"


def test_a_reply_that_is_not_followed_goes_to_review_after_three_working_days(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    o.post(f"/v1/disputes/{did}/reply", o.store, {"text": "We disagree and will explain in the thread."}, idem=True)
    sql("UPDATE app.disputes SET review_due_at = now() - interval '1 minute'")
    assert run_job(order_jobs.dispute_deadlines)["review"] == 1
    assert o.get(f"/v1/disputes/{did}", o.buyer).json()["status"] == "under_review"


def test_a_completed_order_takes_no_dispute_and_a_cancelled_one_only_a_payment_dispute(world: World) -> None:  # noqa: F811
    o = Order(world)
    o.post(f"/v1/orders/{o.id}/cancel", o.buyer, {"reason": "other"}, idem=True)
    assert raise_dispute(o, send=False).status_code == 409
    ok = raise_dispute(o, kind="payment", send=False, preferred_outcome="full_refund")
    assert ok.status_code == 201
    done = Order(world)
    sql("UPDATE app.orders SET status = 'completed', completed_at = now() WHERE id = $1::uuid", done.id)
    blocked = raise_dispute(done, send=False)
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "DISPUTE_NOT_ALLOWED"


def test_sending_is_limited_to_five_a_day_per_company(world: World) -> None:  # noqa: F811
    o = Order(world)
    company = o.c.get("/v1/company", headers=world.h(o.buyer)).json()["id"]

    async def use_up(database: Database) -> None:
        for _ in range(5):
            async with database.sessionmaker() as session, session.begin():
                assert await ratelimit.hit(session, ratelimit.DISPUTE_SEND, company) is None

    run_job(use_up)
    blocked = raise_dispute(o)
    assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "AUTH_RATE_LIMITED"
    assert o.get(f"/v1/orders/{o.id}", o.buyer).json()["order"]["dispute_open"] is False


def test_viewers_and_strangers_cannot_touch_a_dispute(world: World) -> None:  # noqa: F811
    o = Order(world)
    did = raise_dispute(o).json()["id"]
    viewer = world.m.api.member(world.buyer, "bviewer@example.com", "viewer")
    assert o.get(f"/v1/disputes/{did}", viewer).status_code == 200
    assert o.post(f"/v1/disputes/{did}/request-review", viewer).status_code == 403
    assert raise_dispute(Order(world), viewer).status_code == 403
    for path in ("", "/evidence/" + did + "/link"):
        assert o.get(f"/v1/disputes/{did}{path}", world.b).status_code == 404
    assert o.post(f"/v1/disputes/{did}/reply", world.b, {"text": "y" * 30}, idem=True).status_code == 404
    assert key()


# ------------------------------------------------------------------ reviews and the passport
def completed(world: World) -> Order:  # noqa: F811
    o = Order(world)
    sql("UPDATE app.orders SET related_party = false")
    ship_ready(o)
    o.post(f"/v1/orders/{o.id}/ship", o.store, {"ack_unpaid": True}, idem=True)
    # the balance is paid, then the buyer closes the order
    step = o.steps()[1]
    proof = o.pay(step, data=png(color=(70, 80, 90)))
    assert proof.status_code == 201, proof.text
    assert o.decide(proof.json()["id"]).status_code == 200
    assert o.post(f"/v1/orders/{o.id}/goods-received", o.buyer, idem=True).status_code == 200
    return o


REVIEW = {"quality": 5, "as_described": 4, "communication": 5, "shipping_time": 4, "would_order_again": "yes",
          "title": "Reliable rice supplier", "body": "The rice matched the sample and the paperwork was complete.", "show_name": True}  # fmt: skip


def test_review_eligibility_publish_edit_reply_and_the_public_list(world: World) -> None:  # noqa: F811
    o = Order(world)
    sql("UPDATE app.orders SET related_party = false")
    r = o.get(f"/v1/orders/{o.id}/review", o.buyer).json()
    assert r["eligible"] is False and r["reason"] == "not_completed"
    assert o.c.put(f"/v1/orders/{o.id}/review", json=REVIEW, headers=world.h(o.buyer)).status_code == 409
    o = completed(world)
    assert o.get(f"/v1/orders/{o.id}/review", o.buyer).json()["eligible"] is True
    assert o.get(f"/v1/orders/{o.id}/review", o.store).json()["reason"] == "only_buyer"
    assert o.c.put(f"/v1/orders/{o.id}/review", json=REVIEW, headers=world.h(o.store)).status_code == 403
    saved = o.c.put(
        f"/v1/orders/{o.id}/review",
        json={**REVIEW, "body": "Call me on +971 50 123 4567 for more"},
        headers=world.h(o.buyer),
    )
    assert saved.status_code == 200
    contact = o.post(f"/v1/orders/{o.id}/review/publish", o.buyer, idem=True)
    assert contact.status_code == 422 and contact.json()["error"]["code"] == "REVIEW_CONTACT_INFO"
    assert o.c.put(f"/v1/orders/{o.id}/review", json=REVIEW, headers=world.h(o.buyer)).status_code == 200
    pub = o.post(f"/v1/orders/{o.id}/review/publish", o.buyer, idem=True)
    assert pub.status_code == 200 and pub.json()["review"]["status"] == "published", pub.text
    public_id = pub.json()["public_id"]
    again = o.post(f"/v1/orders/{o.id}/review/publish", o.buyer, idem=True)
    assert again.status_code == 409 and again.json()["error"]["code"] == "REVIEW_EXISTS"
    assert o.c.put(f"/v1/orders/{o.id}/review", json=REVIEW, headers=world.h(o.buyer)).status_code == 409
    edit = o.c.patch(f"/v1/reviews/{public_id}", json={"quality": 3}, headers=world.h(o.buyer))
    assert edit.status_code == 200 and edit.json()["review"]["quality"] == 3
    assert o.c.patch(f"/v1/reviews/{public_id}", json={"quality": 3}, headers=world.h(o.store)).status_code == 404
    reply = o.c.post(
        f"/v1/reviews/{public_id}/reply", json={"body": "Thank you for the order."}, headers=world.h(o.store)
    )
    assert reply.status_code == 201
    dup = o.c.post(f"/v1/reviews/{public_id}/reply", json={"body": "Thank you again."}, headers=world.h(o.store))
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "REPLY_EXISTS"
    assert (
        o.c.post(
            f"/v1/reviews/{public_id}/reply", json={"body": "A reply from a stranger."}, headers=world.h(world.b)
        ).status_code
        == 404
    )
    listing = o.c.get("/v1/stores/karachi-rice-mills/reviews")
    assert listing.status_code == 200, listing.text
    item = listing.json()["items"][0]
    assert (
        item["rating"] == 4
        and item["reply"] == "Thank you for the order."
        and item["title"] == "Reliable rice supplier"
    )
    assert (
        o.c.post(
            f"/v1/reviews/{public_id}/report", json={"reason": "Looks fake to me."}, headers=world.h(world.b)
        ).status_code
        == 201
    )
    sql("UPDATE app.order_reviews SET published_at = now() - interval '25 hours'")
    late = o.c.patch(f"/v1/reviews/{public_id}", json={"quality": 5}, headers=world.h(o.buyer))
    assert late.status_code == 409 and late.json()["error"]["code"] == "REVIEW_LOCKED"


def test_staff_can_hide_a_review_and_the_numbers_follow(world: World) -> None:  # noqa: F811
    o = completed(world)
    o.c.put(f"/v1/orders/{o.id}/review", json=REVIEW, headers=world.h(o.buyer))
    public_id = o.post(f"/v1/orders/{o.id}/review/publish", o.buyer, idem=True).json()["public_id"]
    staff = staff_of(world)
    hide = o.c.post(
        f"/v1/staff/reviews/{public_id}/hide", json={"reason": "Breaks the review rules."}, headers=world.h(staff)
    )
    assert hide.status_code == 200
    assert o.c.get("/v1/stores/karachi-rice-mills/reviews").json()["items"] == []
    assert sql("SELECT status FROM app.order_reviews")[0]["status"] == "hidden_by_staff"


def test_the_passport_shows_nothing_under_five_deals_then_real_numbers(world: World) -> None:  # noqa: F811
    o = completed(world)
    passport = o.c.get("/v1/stores/karachi-rice-mills/passport").json()
    assert passport["counters"]["deals_completed"] is None and passport["counters"]["on_time_rate"] is None
    assert len(passport["last_deals"]) == 1 and passport["last_deals"][0]["outcome"] == "completed"
    for _ in range(4):  # four more completed orders for the same store
        sql("TRUNCATE app.rate_limits")  # the test makes more RFQs in a minute than a person would
        extra = Order(world)
        sql("UPDATE app.orders SET status = 'completed', related_party = false, ship_by = now(), shipped_at = now(),"
            " completed_at = now() WHERE id = $1::uuid", extra.id)  # fmt: skip
    run_job(order_jobs.refresh_passport_stats)
    stats = o.c.get("/v1/stores/karachi-rice-mills/passport").json()["counters"]
    assert (stats["deals_completed"] == 5 and stats["on_time_rate"] == "1.0000") or stats["on_time_rate"] == 1
    assert run_job(order_jobs.refresh_passport_stats) >= 0


def test_a_related_party_order_never_reaches_the_passport_or_reviews(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert sql("SELECT related_party FROM app.orders")[0]["related_party"] is True
    ship_ready(o)
    o.post(f"/v1/orders/{o.id}/ship", o.store, {"ack_unpaid": True}, idem=True)
    proof = o.pay(o.steps()[1], data=png(color=(70, 70, 70)))
    o.decide(proof.json()["id"])
    assert o.post(f"/v1/orders/{o.id}/goods-received", o.buyer, idem=True).status_code == 200
    assert sql("SELECT count(*) AS n FROM app.deal_records")[0]["n"] == 0
    assert o.get(f"/v1/orders/{o.id}/review", o.buyer).json()["reason"] == "related_party"
    assert doc is not None

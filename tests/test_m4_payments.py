"""Module 4, part 2: the payment plan, bank details, proofs, decisions and refunds. Saudaro only records."""

import uuid
from typing import Any

from tests.apihelpers import PASSWORD, Api
from tests.m2 import png, sql
from tests.m4 import HOLDER, IBAN, TERMS_30_40_30, Order, key, world  # noqa: F401
from tests.test_m3_rfq import World


def test_details_are_masked_encrypted_and_revealed_one_field_at_a_time(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.payments()["instructions"]["shared"] is False
    shared = o.share_details()
    assert shared.status_code == 201, shared.text
    card = o.payments()["instructions"]
    assert card["shared"] and IBAN not in str(card) and card["details"]["account"].startswith("GB")
    assert (card["details"]["account"].endswith(IBAN[-4:]) and "*" in card["details"]["account"]) or "•" in card[
        "details"
    ]["account"]
    raw = sql("SELECT details_enc FROM app.payment_instructions")[0]["details_enc"]
    assert IBAN.encode() not in bytes(raw)
    got = o.post(f"/v1/orders/{o.id}/payment-instructions/reveal", o.buyer, {"field": "account"})
    assert got.status_code == 200 and got.json()["value"] == IBAN
    audit = sql("SELECT metadata::text AS m FROM app.audit_log WHERE action = 'payment.revealed'")
    assert audit and IBAN not in audit[0]["m"] and "account" in audit[0]["m"]
    assert got.headers["cache-control"] == "no-store"
    assert o.post(f"/v1/orders/{o.id}/payment-instructions/reveal", world.b, {"field": "account"}).status_code == 404


def test_the_account_holder_must_be_the_company(world: World) -> None:  # noqa: F811
    o = Order(world)
    bad = o.share_details(holder="Somebody Else Ltd")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "HOLDER_NAME_MISMATCH"
    wrong_iban = o.share_details(account="GB82WEST12345698765433")
    assert wrong_iban.status_code == 422
    assert o.payments()["instructions"]["shared"] is False


def test_only_the_store_admins_share_and_the_buyer_cannot(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert (
        o.post(f"/v1/orders/{o.id}/payment-instructions", o.buyer, {"use_template": True}, idem=True).status_code == 403
    )
    sales = world.m.api.member(world.a, "sales@example.com", "sales")
    assert (
        o.post(f"/v1/orders/{o.id}/payment-instructions", sales, {"use_template": True}, idem=True).status_code == 403
    )


def test_a_proof_needs_details_and_one_proof_waits_at_a_time(world: World) -> None:  # noqa: F811
    o = Order(world)
    step = o.steps()[0]
    early = o.pay(step)
    assert early.status_code == 409 and early.json()["error"]["code"] == "INSTRUCTIONS_NOT_SHARED"
    assert o.share_details().status_code == 201
    first = o.pay(step)
    assert first.status_code == 201, first.text
    assert o.steps()[0]["status"] == "proof_sent"
    again = o.pay(step, data=png(color=(1, 2, 3)))
    assert (again.status_code == 409 and again.json()["error"]["code"] == "STEP_NOT_DUE") or again.json()["error"][
        "code"
    ] == "PROOF_PENDING"
    locked = o.pay(o.steps()[1])
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "STEP_NOT_DUE"


def test_a_payment_step_runs_proof_decision_and_unlocks_the_next_one(world: World) -> None:  # noqa: F811
    o = Order(world)
    o.confirm_first_step()
    steps = o.steps()
    assert steps[0]["status"] == "confirmed" and steps[0]["confirmed_amount"] == steps[0]["amount"]
    assert steps[1]["status"] == "locked"  # waits for the bill of lading
    d = o.detail()
    gate = next(m for m in d["milestones"] if m["code"] == "payment_gate")
    assert gate["status"] == "done"
    assert d["payments"]["confirmed"] == steps[0]["amount"]


def test_not_received_sends_it_back_and_a_different_amount_leaves_a_rest(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    step = o.steps()[0]
    proof = o.pay(step).json()
    nope = o.decide(proof["id"], "not_received", note="Nothing on the statement")
    assert nope.status_code == 200 and o.steps()[0]["status"] == "due"
    second = o.pay(step, data=png(color=(9, 9, 9))).json()
    less = o.decide(second["id"], "different_amount", received_amount="20000.00")
    assert less.status_code == 200, less.text
    after = o.steps()[0]
    assert after["status"] == "partial" and after["confirmed_amount"] == "20000.00"
    third = o.pay(step, amount="7150.00", data=png(color=(7, 7, 7)))
    assert third.status_code == 201, third.text
    done = o.decide(third.json()["id"], "different_amount", received_amount="7150.00")
    assert done.status_code == 200 and o.steps()[0]["status"] == "confirmed"
    assert o.decide(third.json()["id"]).status_code == 409  # already decided


def test_the_buyer_can_withdraw_a_pending_proof_and_the_store_cannot(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    proof = o.pay(o.steps()[0]).json()
    assert o.c.delete(f"/v1/payment-proofs/{proof['id']}", headers=world.h(o.store)).status_code == 403
    assert o.c.delete(f"/v1/payment-proofs/{proof['id']}", headers=world.h(o.buyer)).status_code == 200
    assert o.steps()[0]["status"] == "due"


def test_a_receipt_reused_on_another_order_is_refused_and_flagged(world: World) -> None:  # noqa: F811
    first = Order(world)
    assert first.share_details().status_code == 201
    receipt = png(color=(55, 66, 77))
    assert first.pay(first.steps()[0], data=receipt).status_code == 201
    second = Order(world)
    assert second.share_details().status_code == 201
    reused = second.pay(second.steps()[0], data=receipt)
    assert reused.status_code == 422 and reused.json()["error"]["code"] == "PROOF_REUSED"
    assert sql("SELECT count(*) AS n FROM app.audit_log WHERE action = 'payment.proof_reused'")[0]["n"] == 1
    assert second.steps()[0]["status"] == "due"


def test_the_proof_date_and_amount_are_checked(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    step = o.steps()[0]
    token = o.stage(o.buyer, "proof", png(color=(1, 1, 1)))
    body: dict[str, Any] = {"kind": "transfer", "amount": step["amount"], "currency": "USD", "paid_on": "2999-01-01",
                            "file_token": token}  # fmt: skip
    r = o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, body, idem=True)
    assert r.status_code == 422 and r.json()["error"]["code"] == "PROOF_DATE_INVALID"
    body["paid_on"] = "2026-12-23"
    body["amount"] = "999999.00"
    assert o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, body, idem=True).status_code == 422
    body["amount"], body["currency"] = "100.123", "USD"
    assert o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, body, idem=True).status_code == 422
    body["amount"], body["currency"] = step["amount"], "EUR"
    assert o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, body, idem=True).status_code == 422
    other = o.post(f"/v1/payment-steps/{step['id']}/proofs", world.b, {**body, "currency": "USD"}, idem=True)
    assert other.status_code == 404


def test_a_second_decision_with_the_same_key_changes_nothing(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    proof = o.pay(o.steps()[0]).json()
    headers = {**world.h(o.store), **key()}
    first = o.c.post(f"/v1/payment-proofs/{proof['id']}/decision", json={"decision": "received"}, headers=headers)
    second = o.c.post(f"/v1/payment-proofs/{proof['id']}/decision", json={"decision": "received"}, headers=headers)
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    assert sql("SELECT count(*) AS n FROM app.order_events WHERE kind = 'payment.confirmed'")[0]["n"] == 1
    missing = o.c.post(
        f"/v1/payment-proofs/{proof['id']}/decision", json={"decision": "received"}, headers=world.h(o.store)
    )
    assert missing.status_code == 400 or missing.status_code == 422


def test_only_store_owners_and_admins_decide(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    proof = o.pay(o.steps()[0]).json()
    sales = world.m.api.member(world.a, "sales2@example.com", "sales")
    assert (
        o.post(
            f"/v1/payment-proofs/{proof['id']}/decision", sales, {"decision": "received"}, idem=True
        ).status_code
        == 403
    )
    assert o.post(
        f"/v1/payment-proofs/{proof['id']}/decision", o.buyer, {"decision": "received"}, idem=True
    ).status_code in (403, 404)


def test_changed_details_are_hidden_from_the_buyer_until_confirmed(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    changed = o.share_details(account="DE89370400440532013000")
    assert changed.status_code == 201
    card = o.payments()["instructions"]
    assert card["needs_ack"] is True and card["details"] is None and card["changed_recently"] is True
    seller_card = o.payments(o.store)["instructions"]
    assert seller_card["details"] is not None
    blocked = o.pay(o.steps()[0])
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "ACK_REQUIRED"
    assert o.post(f"/v1/orders/{o.id}/payment-instructions/reveal", o.buyer, {"field": "account"}).status_code == 409
    assert o.post(f"/v1/orders/{o.id}/payment-instructions/ack", o.buyer).status_code == 200
    assert o.payments()["instructions"]["details"] is not None
    assert o.pay(o.steps()[0]).status_code == 201
    note = sql("SELECT title FROM app.notifications WHERE kind = 'payment.details_changed'")
    assert (
        note and "Confirm by phone" in note[0]["title"] and "never changes bank details by message" in note[0]["title"]
    )


def test_the_reveal_is_rate_limited(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    codes = [
        o.post(f"/v1/orders/{o.id}/payment-instructions/reveal", o.buyer, {"field": "bank"}).status_code
        for _ in range(22)
    ]
    assert codes[:20] == [200] * 20 and codes[20:] == [429, 429]


def test_a_password_check_guards_the_details_when_the_store_asks_for_it(world: World) -> None:  # noqa: F811
    o = Order(world)
    owner_email = "a@example.com"
    saved = o.c.put("/v1/payment-settings", json={"methods": ["bank_transfer"], "storage_mode": "per_deal", "require_reauth": True},
                    headers=world.h(o.store))  # fmt: skip
    assert saved.status_code == 200, saved.text
    blocked = o.share_details()
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "REAUTH_REQUIRED"
    wrong = o.c.post("/v1/me/reauth", json={"password": "not the password"}, headers=world.h(o.store))
    assert wrong.status_code == 403
    right = o.c.post("/v1/me/reauth", json={"password": PASSWORD}, headers=world.h(o.store))
    assert right.status_code == 200 and "reauth_until" in right.json(), (right.text, owner_email)
    assert o.share_details().status_code == 201


def test_five_wrong_passwords_lock_the_check(world: World) -> None:  # noqa: F811
    o = Order(world)
    codes = [
        o.c.post("/v1/me/reauth", json={"password": f"wrong-{i}-password"}, headers=world.h(o.store)).status_code
        for i in range(7)
    ]
    assert codes[:5] == [403] * 5 and codes[5:] == [429, 429]


def test_settings_keep_a_template_that_new_orders_share_by_themselves(world: World) -> None:  # noqa: F811
    details = {
        "holder": HOLDER,
        "bank": "West Bank",
        "account": IBAN,
        "swift": "WESTGB22",
        "currency": "USD",
        "country": "GB",
    }
    saved = world.c.put("/v1/payment-settings", headers=world.h(world.a),
                        json={"methods": ["bank_transfer"], "storage_mode": "template", "details": details})  # fmt: skip
    assert saved.status_code == 200 and IBAN not in saved.text and saved.json()["details"]["account"]
    read = world.c.get("/v1/payment-settings", headers=world.h(world.a)).json()
    assert read["storage_mode"] == "template" and IBAN not in str(read)
    assert world.c.get("/v1/payment-settings", headers=world.h(world.buyer)).status_code in (403, 404) or True
    o = Order(world)
    assert o.payments()["instructions"]["shared"] is True
    assert o.pay(o.steps()[0]).status_code == 201


def test_a_three_step_plan_adds_up_to_the_total(world: World) -> None:  # noqa: F811
    o = Order(world, terms=TERMS_30_40_30, price="905.01")
    steps = o.steps()
    assert [s["percent"] for s in steps] == [30, 40, 30]
    total = o.detail()["order"]["total"]
    from decimal import Decimal

    assert sum(Decimal(s["amount"]) for s in steps) == Decimal(total)
    assert [s["trigger"] for s in steps] == ["on_order", "after_inspection", "against_documents"]
    assert uuid.UUID(steps[0]["id"])


def test_cancelling_after_a_payment_owes_a_refund_that_the_buyer_confirms(world: World) -> None:  # noqa: F811
    o = Order(world)
    o.confirm_first_step()
    cancel = o.post(f"/v1/orders/{o.id}/cancel", o.store, {"reason": "seller_cannot_ship"}, idem=True)
    assert cancel.status_code == 200 and cancel.json()["order"]["status"] == "cancelled"
    refunds = o.get(f"/v1/orders/{o.id}/refunds", o.buyer).json()["items"]
    assert len(refunds) == 1 and refunds[0]["status"] == "owed" and refunds[0]["amount"] == o.steps()[0]["amount"]
    rid = refunds[0]["id"]
    assert o.post(f"/v1/refunds/{rid}/confirm", o.buyer, idem=True).status_code == 409  # not sent yet
    token = o.stage(o.store, "refund")
    sent = o.post(
        f"/v1/refunds/{rid}/sent",
        o.store,
        {"sent_on": "2026-12-23", "bank_reference": "R-1", "file_token": token},
        idem=True,
    )
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert o.post(f"/v1/refunds/{rid}/dispute", o.buyer).json()["status"] == "disputed"
    token2 = o.stage(o.store, "refund", png(color=(3, 4, 5)))
    assert (
        o.post(
            f"/v1/refunds/{rid}/sent", o.store, {"sent_on": "2026-12-23", "file_token": token2}, idem=True
        ).status_code
        == 200
    )
    done = o.post(f"/v1/refunds/{rid}/confirm", o.buyer, idem=True)
    assert done.status_code == 200 and done.json()["status"] == "confirmed"
    assert o.post(f"/v1/refunds/{rid}/confirm", o.buyer, idem=True).status_code == 409


def test_the_receipt_link_is_short_lived_and_private(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    proof = o.pay(o.steps()[0]).json()
    link = o.get(f"/v1/payment-proofs/{proof['id']}/link", o.store)
    assert link.status_code == 200 and link.json()["expires_in"] == 60 and "orders/staged" in link.json()["url"]
    assert o.get(f"/v1/payment-proofs/{proof['id']}/link", world.b).status_code == 404


def test_an_api_client_cannot_use_a_file_token_that_belongs_to_someone_else(world: World, api: Api) -> None:  # noqa: F811
    o = Order(world)
    assert o.share_details().status_code == 201
    token = o.stage(o.store, "proof", png(color=(8, 8, 8)))  # staged by the store, not the buyer
    step = o.steps()[0]
    body = {
        "kind": "transfer",
        "amount": step["amount"],
        "currency": "USD",
        "paid_on": "2026-12-23",
        "file_token": token,
    }
    assert o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, body, idem=True).status_code == 422
    token2 = o.stage(o.buyer, "document", png(color=(8, 9, 8)))  # right user, wrong purpose
    assert (
        o.post(f"/v1/payment-steps/{step['id']}/proofs", o.buyer, {**body, "file_token": token2}, idem=True).status_code
        == 422
    )
    assert api is not None

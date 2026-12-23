"""Module 4, part 3: production to completion, documents and their warnings, cancel rules, roles."""

from datetime import UTC, datetime, timedelta
from typing import Any

from saudaro_api.jobs import order_jobs
from tests.m2 import png, sql
from tests.m4 import Order, key, run_job, world  # noqa: F401
from tests.test_m3_rfq import World

BUYER_NAME = "Dubai Foods"


def doc(o: Order, who: dict[str, Any], code: str, **over: Any) -> Any:
    body: dict[str, Any] = {
        "file_token": o.stage(who, "document", png(color=(len(code), len(str(over)), 3)), "doc.png")
    }
    body.update(over)
    return o.post(f"/v1/orders/{o.id}/documents/{code}/files", who, body, idem=True)


def ship_ready(o: Order) -> None:
    """Advance confirmed, production finished and a final bill of lading: the store may ship."""
    o.confirm_first_step()
    assert o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 100}, headers=o.w.h(o.store)).status_code == 200
    r = doc(o, o.store, "bill_of_lading", parties={"consignee": BUYER_NAME}, issue_date="2026-12-23")
    assert r.status_code == 201, r.text


def test_production_shipping_delivery_and_completion(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert sql("SELECT related_party FROM app.orders")[0]["related_party"] is True  # both owners use example.com
    sql("UPDATE app.orders SET related_party = false")
    ship_ready(o)
    assert o.detail()["order"]["status"] == "in_production"
    steps = o.steps()
    assert steps[1]["status"] == "due"  # the final bill of lading opened the "against documents" step
    shipped = o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True)
    assert shipped.status_code == 200 and shipped.json()["order"]["status"] == "shipped"
    assert o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True).status_code == 409
    delivered = o.post(f"/v1/orders/{o.id}/delivered", o.store, idem=True)
    assert delivered.status_code == 200 and delivered.json()["order"]["status"] == "delivered"
    # the buyer says all is good; the order completes and the passport records it
    done = o.post(f"/v1/orders/{o.id}/goods-received", o.buyer, idem=True)
    assert done.status_code == 200 and done.json()["order"]["status"] == "completed"
    assert sql("SELECT count(*) AS n FROM app.deal_records WHERE order_id IS NOT NULL")[0]["n"] == 1
    assert o.post(f"/v1/orders/{o.id}/cancel", o.buyer, {"reason": "other"}, idem=True).status_code == 409


def test_shipping_waits_for_production_the_bill_of_lading_and_unpaid_steps(world: World) -> None:  # noqa: F811
    o = Order(world)
    early = o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True)
    assert early.status_code == 409 and early.json()["error"]["code"] in ("ORDER_BAD_STATE", "MILESTONE_ORDER")
    assert (
        o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 100}, headers=world.h(o.store)).status_code == 200
    )
    no_bl = o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True)
    assert no_bl.status_code == 409 and no_bl.json()["error"]["code"] == "MILESTONE_ORDER"
    assert doc(o, o.store, "bill_of_lading", parties={"consignee": BUYER_NAME}, is_draft=True).status_code == 201
    still = o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True)
    assert still.status_code == 409 and still.json()["error"]["code"] == "MILESTONE_ORDER"
    assert doc(o, o.store, "bill_of_lading", parties={"consignee": BUYER_NAME}).status_code == 201
    unpaid = o.post(f"/v1/orders/{o.id}/ship", o.store, {}, idem=True)
    assert unpaid.status_code == 409 and unpaid.json()["error"]["code"] == "UNPAID_STEP"
    assert o.post(f"/v1/orders/{o.id}/ship", o.store, {"ack_unpaid": True}, idem=True).status_code == 200


def test_production_can_go_down_only_with_a_note(world: World) -> None:  # noqa: F811
    o = Order(world)
    h = world.h(o.store)
    assert o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 60}, headers=h).status_code == 200
    assert o.detail()["order"]["status"] == "in_production"
    assert o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 40}, headers=h).status_code == 422
    assert (
        o.c.patch(
            f"/v1/orders/{o.id}/production", json={"progress": 40, "note": "Machine fault"}, headers=h
        ).status_code
        == 200
    )
    assert o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 101}, headers=h).status_code == 422
    assert (
        o.c.patch(f"/v1/orders/{o.id}/production", json={"progress": 70}, headers=world.h(o.buyer)).status_code == 403
    )


def test_the_shipment_and_inspection_and_shipping_instructions(world: World) -> None:  # noqa: F811
    o = Order(world, terms="T/T 30% advance, 40% after inspection, 30% against documents")
    h = world.h(o.store)
    s = o.c.put(
        f"/v1/orders/{o.id}/shipment", json={"carrier": "MSC", "booking_no": "B-1", "etd": "2027-01-10"}, headers=h
    )
    assert s.status_code == 200 and s.json()["carrier"] == "MSC"
    assert (
        o.c.put(f"/v1/orders/{o.id}/shipment", json={"tracking_url": "http://x.example"}, headers=h).status_code == 422
    )
    assert o.c.put(f"/v1/orders/{o.id}/shipment", json={"carrier": "x"}, headers=world.h(o.buyer)).status_code == 403
    insp = o.detail()["milestones"][3]
    assert insp["code"] == "inspection" and insp["status"] == "pending"
    booked = o.post(
        f"/v1/orders/{o.id}/inspection", o.buyer, {"inspector": "SGS", "date": "2027-01-05", "place": "Karachi"}
    )
    assert booked.status_code == 200
    assert o.steps()[1]["status"] == "locked"
    passed = o.post(
        f"/v1/orders/{o.id}/inspection", o.buyer, {"inspector": "SGS", "date": "2027-01-05", "result": "passed"}
    )
    assert passed.status_code == 200
    assert o.steps()[1]["status"] == "due"  # "after inspection" opened
    si = o.post(
        f"/v1/orders/{o.id}/shipping-instructions", o.buyer, {"consignee": BUYER_NAME, "notify_party": BUYER_NAME}
    )
    assert si.status_code == 200
    assert (
        o.post(
            f"/v1/orders/{o.id}/shipping-instructions", o.store, {"consignee": "x y", "notify_party": "x y"}
        ).status_code
        == 403
    )


def test_a_skipped_inspection_can_still_be_booked(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert o.detail()["milestones"][3]["status"] == "skipped"
    r = o.post(f"/v1/orders/{o.id}/inspection", o.buyer, {"inspector": "Bureau Veritas", "date": "2027-01-05"})
    assert r.status_code == 200 and o.detail()["milestones"][3]["status"] == "current"


def test_viewers_read_and_cannot_change_anything(world: World) -> None:  # noqa: F811
    o = Order(world)
    viewer = world.m.api.member(world.a, "viewer@example.com", "viewer")
    assert o.get(f"/v1/orders/{o.id}", viewer).status_code == 200
    assert o.get(f"/v1/orders/{o.id}/payments", viewer).status_code == 200
    for method, path, body in (
        ("patch", f"/v1/orders/{o.id}/production", {"progress": 10}),
        ("post", f"/v1/orders/{o.id}/ship", {}),
        ("post", f"/v1/orders/{o.id}/cancel", {"reason": "other"}),
        ("post", f"/v1/orders/{o.id}/delivered", None),
        ("post", f"/v1/orders/{o.id}/payment-instructions", {"use_template": True}),
    ):
        r = getattr(o.c, method)(path, json=body, headers={**world.h(viewer), **key()})
        assert r.status_code == 403, (path, r.status_code)


def test_cancel_is_allowed_before_shipping_and_closes_the_order(world: World) -> None:  # noqa: F811
    o = Order(world)
    bad = o.post(f"/v1/orders/{o.id}/cancel", o.buyer, {"reason": "nonsense"}, idem=True)
    assert bad.status_code == 422
    r = o.post(f"/v1/orders/{o.id}/cancel", o.buyer, {"reason": "terms_changed", "note": "Prices moved"}, idem=True)
    assert r.status_code == 200 and r.json()["order"]["status"] == "cancelled"
    assert all(s["status"] == "cancelled" for s in o.steps())
    assert o.detail()["tasks"] == []
    assert o.post(f"/v1/orders/{o.id}/cancel", o.store, {"reason": "other"}, idem=True).status_code == 409
    deal = sql("SELECT status FROM app.deals")[0]["status"]
    assert deal == "cancelled"
    shipped_cancel = Order(world)
    ship_ready(shipped_cancel)
    assert (
        shipped_cancel.post(f"/v1/orders/{shipped_cancel.id}/ship", shipped_cancel.store, {}, idem=True).status_code
        == 200
    )
    late = shipped_cancel.post(
        f"/v1/orders/{shipped_cancel.id}/cancel", shipped_cancel.buyer, {"reason": "other"}, idem=True
    )
    assert late.status_code == 409 and late.json()["error"]["code"] == "ORDER_BAD_STATE"


def test_lists_filters_counts_tasks_and_activity(world: World) -> None:  # noqa: F811
    a, b = Order(world), Order(world)
    page = a.get("/v1/orders", a.buyer).json()
    assert page["counts"]["all"] == 2 and page["counts"]["confirmed"] == 2 and len(page["items"]) == 2
    assert a.get("/v1/orders?status=active", a.buyer).json()["counts"]["active"] == 2
    assert [i["number"] for i in a.get(f"/v1/orders?q={b.detail()['order']['number']}", a.buyer).json()["items"]] == [
        b.detail()["order"]["number"]
    ]
    assert a.get("/v1/orders?role=seller", a.buyer).json()["items"] == []
    assert len(a.get("/v1/orders?role=seller", a.store).json()["items"]) == 2
    assert a.get("/v1/orders?needs_action=true", a.buyer).json()["counts"]["all"] == 2
    first = a.get("/v1/orders?limit=1", a.buyer).json()
    assert len(first["items"]) == 1 and first["next_cursor"]
    second = a.get(f"/v1/orders?limit=1&cursor={first['next_cursor']}", a.buyer).json()
    assert second["items"][0]["id"] != first["items"][0]["id"] and second["next_cursor"] is None
    assert a.get(f"/v1/orders?limit=1&cursor={first['next_cursor']}&status=completed", a.buyer).status_code == 422
    assert a.get("/v1/orders?status=bogus", a.buyer).status_code == 422
    tasks = a.get("/v1/me/tasks", a.buyer).json()
    assert {t["kind"] for t in tasks["items"]} >= {"pay_milestone", "upload_document"} and tasks["server_time"]
    act = a.get(f"/v1/orders/{a.id}/activity", a.buyer).json()
    assert act["items"] and act["items"][-1]["kind"] == "order.created"


# ------------------------------------------------------------------ documents
def test_documents_slots_versions_and_signed_links(world: World) -> None:  # noqa: F811
    o = Order(world)
    docs = o.get(f"/v1/orders/{o.id}/documents", o.buyer).json()
    codes = [d["code"] for d in docs["items"]]
    assert "proforma_invoice" in codes and "bill_of_lading" in codes and "letter_of_credit" in codes
    assert docs["progress"]["done"] == 0 and docs["customs_checklist"]
    lc = next(d for d in docs["items"] if d["code"] == "letter_of_credit")
    assert lc["required"] is False  # a T/T order has no L/C
    wrong = doc(o, o.buyer, "bill_of_lading")
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "DOC_SIDE_NOT_ALLOWED"
    assert doc(o, o.buyer, "nonsense").status_code == 404
    v1 = doc(o, o.store, "proforma_invoice", reference_no="PI-1")
    assert v1.status_code == 201 and v1.json()["file"]["version"] == 1
    v2 = doc(o, o.store, "proforma_invoice", reference_no="PI-2")
    assert v2.json()["file"]["version"] == 2
    listing = o.get(f"/v1/orders/{o.id}/documents", o.buyer).json()
    assert listing["progress"]["done"] == 1
    fid = next(d for d in listing["items"] if d["code"] == "proforma_invoice")["file"]["id"]
    link = o.get(f"/v1/order-document-files/{fid}/link", o.buyer)
    assert link.status_code == 200 and link.json()["expires_in"] == 60
    assert o.get(f"/v1/order-document-files/{fid}/link", world.b).status_code == 404
    assert o.get(f"/v1/orders/{o.id}/documents", world.b).status_code == 404


def test_acceptance_is_recorded_for_each_side(world: World) -> None:  # noqa: F811
    o = Order(world)
    pid = next(
        d for d in o.get(f"/v1/orders/{o.id}/documents", o.buyer).json()["items"] if d["code"] == "proforma_invoice"
    )["id"]
    assert o.post(f"/v1/order-documents/{pid}/accept", o.buyer).status_code == 409  # nothing uploaded yet
    assert doc(o, o.store, "proforma_invoice").status_code == 201
    mine = o.post(f"/v1/order-documents/{pid}/accept", o.buyer)
    assert mine.status_code == 200 and mine.json()["file"]["accepted_by_buyer"] is True
    assert o.post(f"/v1/order-documents/{pid}/accept", o.store).json()["file"]["accepted_by_seller"] is True
    packing = next(
        d for d in o.get(f"/v1/orders/{o.id}/documents", o.buyer).json()["items"] if d["code"] == "packing_list"
    )["id"]
    assert o.post(f"/v1/order-documents/{packing}/accept", o.buyer).status_code in (409, 400)
    assert o.post(f"/v1/order-documents/{pid}/accept", world.b).status_code == 404


def test_a_name_that_differs_by_one_word_raises_a_warning_that_must_be_acknowledged(world: World) -> None:  # noqa: F811
    o = Order(world)
    ship_ready(o)
    r = doc(o, o.store, "commercial_invoice", parties={"consignee": "Dubai Foods Trading LLC"})
    assert r.status_code == 201 and [w["rule"] for w in r.json()["warnings"]] == ["name_mismatch"]
    warning = r.json()["warnings"][0]
    blocked = doc(o, o.store, "bill_of_lading", parties={"consignee": "Dubai Foods Trading LLC"})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "ISSUES_OPEN"
    ok = doc(o, o.store, "bill_of_lading", parties={"consignee": "Dubai Foods Trading LLC"}, ack_issues=True)
    assert ok.status_code == 201
    ack = o.post(f"/v1/order-document-issues/{warning['id']}/acknowledge", o.buyer)
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"
    fixed = doc(o, o.store, "commercial_invoice", parties={"consignee": BUYER_NAME})
    assert fixed.status_code == 201 and fixed.json()["warnings"] == []


def test_hs_quantity_and_date_checks(world: World) -> None:  # noqa: F811
    o = Order(world)
    r = doc(o, o.store, "packing_list", quantity="150", hs_code="999999")
    rules = {w["rule"] for w in r.json()["warnings"]}
    assert "quantity_mismatch" in rules
    tomorrow = (datetime.now(UTC) + timedelta(days=5)).date().isoformat()
    r2 = doc(o, o.store, "bill_of_lading", issue_date=tomorrow, parties={"consignee": BUYER_NAME}, is_draft=True)
    assert "date_order" in {w["rule"] for w in r2.json()["warnings"]}
    r3 = doc(o, o.store, "packing_list", quantity="100.4")  # within 0.5%
    assert "quantity_mismatch" not in {w["rule"] for w in r3.json()["warnings"]}


def test_the_zip_holds_the_current_files_and_an_index(world: World) -> None:  # noqa: F811
    import io
    import zipfile

    o = Order(world)
    assert doc(o, o.store, "proforma_invoice", reference_no="PI-9").status_code == 201
    r = o.get(f"/v1/orders/{o.id}/documents.zip", o.buyer)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "index.csv" in names and any("proforma_invoice-v1" in n for n in names)
    assert o.get(f"/v1/orders/{o.id}/documents.zip", world.b).status_code == 404


def test_the_zip_refuses_more_than_500_mb(world: World) -> None:  # noqa: F811
    o = Order(world)
    assert doc(o, o.store, "proforma_invoice").status_code == 201
    sql("UPDATE app.order_document_files SET size = 600 * 1024 * 1024")
    r = o.get(f"/v1/orders/{o.id}/documents.zip", o.buyer)
    assert r.status_code == 409 and r.json()["error"]["code"] == "ZIP_TOO_LARGE"


# ------------------------------------------------------------------ jobs
def test_jobs_complete_remind_and_run_twice(world: World) -> None:  # noqa: F811
    o = Order(world)
    ship_ready(o)
    assert o.post(f"/v1/orders/{o.id}/ship", o.store, {"ack_unpaid": True}, idem=True).status_code == 200
    assert o.post(f"/v1/orders/{o.id}/delivered", o.buyer, idem=True).status_code == 200
    assert run_job(order_jobs.auto_complete_orders) == 0  # seven days have not passed
    sql("UPDATE app.orders SET auto_complete_at = now() - interval '1 minute'")
    assert run_job(order_jobs.auto_complete_orders) == 1 and run_job(order_jobs.auto_complete_orders) == 0
    assert o.detail()["order"]["status"] == "completed"
    assert sql("SELECT completed_by FROM app.orders")[0]["completed_by"] == "auto"


def test_payment_and_task_and_document_reminders_go_out_once(world: World) -> None:  # noqa: F811
    o = Order(world)
    sql("UPDATE app.payment_milestones SET due_at = now() + interval '1 day' WHERE position = 1")
    first = run_job(order_jobs.payment_reminders)
    assert first["due_soon"] == 1 and run_job(order_jobs.payment_reminders)["due_soon"] == 0
    sql("UPDATE app.payment_milestones SET due_at = now() - interval '1 day' WHERE position = 1")
    assert (
        run_job(order_jobs.payment_reminders)["overdue"] == 1 and run_job(order_jobs.payment_reminders)["overdue"] == 0
    )
    assert sql("SELECT count(*) AS n FROM app.notifications WHERE kind = 'payment.overdue'")[0]["n"] >= 2
    assert o.payments()["steps"][0]["overdue"] is True
    sql("UPDATE app.order_tasks SET due_at = now() - interval '1 hour'")
    assert run_job(order_jobs.task_reminders) > 0 and run_job(order_jobs.task_reminders) == 0
    sql("UPDATE app.order_documents SET due_at = now() + interval '1 day' WHERE code = 'proforma_invoice'")
    assert run_job(order_jobs.document_due) == 2 and run_job(order_jobs.document_due) == 0  # proforma and contract


def test_dead_letters_are_counted_and_retried_by_staff(world: World) -> None:  # noqa: F811
    from saudaro_api.jobs import chat_jobs

    o = Order(world)
    sql("UPDATE app.orders SET status = 'confirmed'")  # unchanged: just to keep the order for the next lines
    sql(
        "INSERT INTO app.outbox (kind, payload) VALUES ('deal.agreed', '{\"deal_id\": \"11111111-1111-1111-1111-111111111111\"}')"
    )
    sql("INSERT INTO app.outbox (kind, payload) VALUES ('deal.agreed', '{\"nothing\": 1}')")
    for _ in range(11):
        sql("UPDATE app.outbox SET next_attempt_at = NULL WHERE dispatched_at IS NULL AND dead_at IS NULL")
        run_job(chat_jobs.outbox_dispatch)
    dead = sql("SELECT id, attempts FROM app.outbox WHERE dead_at IS NOT NULL")
    assert len(dead) == 1 and dead[0]["attempts"] == 10  # the first row had no deal and simply finished
    assert run_job(order_jobs.dead_letter_alert) == 1
    sql("UPDATE app.profiles SET is_staff = true WHERE email = 'a@example.com'")
    listed = o.c.get("/v1/staff/outbox/dead", headers=world.h(world.a))
    assert listed.status_code == 200 and len(listed.json()["items"]) == 1
    retry = o.c.post(f"/v1/staff/outbox/{dead[0]['id']}/retry", headers=world.h(world.a))
    assert retry.status_code == 200 and run_job(order_jobs.dead_letter_alert) == 0

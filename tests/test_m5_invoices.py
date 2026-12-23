"""Module 5, part 1: invoices from draft to paid, the roles around them and the locks."""

import uuid
from typing import Any

import pytest

from tests.m2 import sql
from tests.m4 import Order, world  # noqa: F401
from tests.m5 import FakeRenderer, renderer  # noqa: F401
from tests.test_m3_rfq import World


def idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


class Inv:
    def __init__(self, o: Order) -> None:
        self.o = o
        self.c = o.c
        self.w = o.w

    def h(self, who: dict[str, Any]) -> dict[str, str]:
        return self.w.h(who)

    def create(self, doc_type: str = "proforma", who: dict[str, Any] | None = None, **extra: Any) -> Any:
        return self.c.post("/v1/invoices", json={"doc_type": doc_type, "order_id": self.o.id, **extra},
                           headers=self.h(who or self.o.store))  # fmt: skip

    def draft(self, doc_type: str = "proforma", **extra: Any) -> dict[str, Any]:
        r = self.create(doc_type, **extra)
        assert r.status_code == 201, r.text
        return dict(r.json())

    def send(self, inv: dict[str, Any], who: dict[str, Any] | None = None, **body: Any) -> Any:
        return self.c.post(
            f"/v1/invoices/{inv['id']}/send", json=body, headers={**self.h(who or self.o.store), **idem()}
        )

    def get(self, inv_id: str, who: dict[str, Any]) -> Any:
        return self.c.get(f"/v1/invoices/{inv_id}", headers=self.h(who))

    def post(self, path: str, who: dict[str, Any], json: Any = None) -> Any:
        return self.c.post(path, json=json or {}, headers=self.h(who))


@pytest.fixture
def inv(world: World, renderer: FakeRenderer) -> Inv:  # noqa: F811
    return Inv(Order(world))


def test_a_draft_is_prefilled_from_the_order(inv: Inv) -> None:
    d = inv.draft()
    assert d["status"] == "draft" and d["number"] is None and d["currency"] == "USD"
    assert d["bill_to_name"] == "Dubai Foods" and len(d["items"]) == 1
    assert d["total"] == "90500.00" and d["allowed_actions"][:3] == ["edit", "send", "delete"]
    assert d["valid_until"] is not None and d["due_date"] is None
    assert inv.get(d["id"], inv.o.buyer).status_code == 404  # a draft is the seller's own
    assert inv.get(d["id"], inv.w.b).status_code == 404


def test_edit_recomputes_totals_and_guards_the_version(inv: Inv) -> None:
    d = inv.draft()
    body = {"version": d["version"], "items": [{"description": "Rice", "quantity": "10", "unit": "MT", "unit_price": "100.005"}],
            "discount": "5"}  # fmt: skip
    r = inv.c.patch(f"/v1/invoices/{d['id']}", json=body, headers=inv.h(inv.o.store))
    assert r.status_code == 200, r.text
    assert (
        r.json()["subtotal"] == "1000.05" and r.json()["total"] == "995.05" and r.json()["version"] == d["version"] + 1
    )
    stale = inv.c.patch(
        f"/v1/invoices/{d['id']}", json={"version": d["version"], "message_text": "x"}, headers=inv.h(inv.o.store)
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_send_numbers_it_locks_it_and_the_buyer_sees_it(inv: Inv, renderer: FakeRenderer) -> None:  # noqa: F811
    d = inv.draft()
    r = inv.send(d)
    assert r.status_code == 200, r.text
    sent = r.json()
    assert sent["status"] == "sent" and sent["number"].startswith("PI-") and sent["number"].endswith("-0001")
    assert len(renderer.pages) == 1 and "Karachi Rice Mills" in renderer.pages[0]
    again = inv.send(d)
    assert again.status_code == 409 and again.json()["error"]["code"] == "INVOICE_LOCKED"
    patched = inv.c.patch(
        f"/v1/invoices/{d['id']}", json={"version": 9, "message_text": "x"}, headers=inv.h(inv.o.store)
    )
    assert patched.status_code == 409 and patched.json()["error"]["code"] == "INVOICE_LOCKED"
    # the buyer sees it, and opening it marks it viewed
    seen = inv.get(d["id"], inv.o.buyer)
    assert seen.status_code == 200 and seen.json()["status"] == "viewed" and "accept" in seen.json()["allowed_actions"]
    assert inv.get(d["id"], inv.w.b).status_code == 404
    listing = inv.c.get("/v1/invoices/received", headers=inv.h(inv.o.buyer)).json()["items"]
    assert [i["id"] for i in listing] == [d["id"]]
    # it filled the Module 4 slot
    assert (
        sql("SELECT count(*) AS n FROM app.order_document_files WHERE reference_no = $1", sent["number"])[0]["n"] == 1
    )
    events = inv.c.get(f"/v1/invoices/{d['id']}/events", headers=inv.h(inv.o.store)).json()["items"]
    assert [e["kind"] for e in events] == ["created", "sent", "viewed"]


def test_the_database_refuses_to_change_a_sent_invoice(inv: Inv) -> None:
    d = inv.draft()
    assert inv.send(d).status_code == 200
    with pytest.raises(Exception, match="cannot be changed"):
        sql("UPDATE app.invoices SET total = total + 1 WHERE id = $1", d["id"])
    with pytest.raises(Exception, match="cannot be changed"):
        sql("DELETE FROM app.invoice_items WHERE invoice_id = $1", d["id"])
    with pytest.raises(Exception, match="cannot be deleted"):
        sql("DELETE FROM app.invoices WHERE id = $1", d["id"])


def test_the_buyer_accepts_a_proforma(inv: Inv) -> None:
    d = inv.draft()
    inv.send(d)
    r = inv.post(f"/v1/invoices/{d['id']}/accept", inv.o.buyer)
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert inv.post(f"/v1/invoices/{d['id']}/accept", inv.o.buyer).status_code == 409
    assert inv.post(f"/v1/invoices/{d['id']}/accept", inv.o.store).status_code == 403  # the seller cannot accept


def test_currency_total_and_item_rules(inv: Inv) -> None:
    bad = inv.create(currency="EUR")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "CURRENCY_MISMATCH"
    d = inv.draft(items=[{"description": "Rice", "quantity": "1", "unit": "MT", "unit_price": "10"}])
    r = inv.send(d)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOTAL_DIFFERS_FROM_ORDER"
    ok = inv.c.patch(f"/v1/invoices/{d['id']}", json={"version": d["version"], "ack_total_differs": True,
                                                      "total_differs_reason": "Part shipment"}, headers=inv.h(inv.o.store))  # fmt: skip
    assert ok.status_code == 200 and inv.send(d).status_code == 200
    sales = inv.w.m.api.member(inv.o.store, "sales@example.com", "sales")
    extra = inv.create(
        who=sales, items=[{"description": "Other goods", "quantity": "1", "unit": "MT", "unit_price": "5"}]
    )
    assert extra.status_code == 422 and extra.json()["error"]["code"] == "ITEM_NOT_IN_ORDER"


def test_roles(inv: Inv) -> None:
    viewer = inv.w.m.api.member(inv.o.store, "viewer@example.com", "viewer")
    assert inv.create(who=viewer).status_code == 403
    assert inv.create(who=inv.o.buyer).status_code == 403  # the buyer is not the seller of the order
    d = inv.draft()
    assert inv.get(d["id"], viewer).status_code == 200 and inv.send(d, who=viewer).status_code == 403
    assert inv.c.delete(f"/v1/invoices/{d['id']}", headers=inv.h(viewer)).status_code == 403
    assert inv.c.delete(f"/v1/invoices/{d['id']}", headers=inv.h(inv.o.store)).status_code == 204


def test_void_credit_note_and_paid_rules(inv: Inv) -> None:
    d = inv.draft("commercial")
    sent = inv.send(d).json()
    assert sent["number"].startswith("CI-") and sent["due_date"] is not None
    sales = inv.w.m.api.member(inv.o.store, "sales@example.com", "sales")
    assert inv.post(f"/v1/invoices/{d['id']}/void", sales, {"reason": "mistake here"}).status_code == 403
    paid = inv.post(f"/v1/invoices/{d['id']}/mark-paid", inv.o.store)
    assert paid.status_code == 409 and paid.json()["error"]["code"] == "PAID_VIA_ORDER"
    item = {"description": "Rice", "quantity": "1", "unit": "MT", "unit_price": "100"}
    too_much = inv.post(f"/v1/invoices/{d['id']}/credit-note", inv.o.store,
                        {"reason": "Short delivery", "items": [{**item, "unit_price": "99999"}]})  # fmt: skip
    assert too_much.status_code == 422 and too_much.json()["error"]["code"] == "CREDIT_TOO_HIGH"
    cn = inv.post(f"/v1/invoices/{d['id']}/credit-note", inv.o.store, {"reason": "Short delivery", "items": [item]})
    assert cn.status_code == 201 and cn.json()["doc_type"] == "credit_note" and cn.json()["status"] == "draft"
    sent_cn = inv.send(cn.json())
    assert sent_cn.status_code == 200 and sent_cn.json()["number"].startswith("CN-")
    v = inv.post(f"/v1/invoices/{d['id']}/void", inv.o.store, {"reason": "Wrong buyer address"})
    assert v.status_code == 200 and v.json()["status"] == "void"
    assert inv.post(f"/v1/invoices/{d['id']}/void", inv.o.store, {"reason": "Wrong buyer address"}).status_code == 409


def test_the_plan_limits_sent_invoices_but_not_drafts_or_credit_notes(inv: Inv) -> None:
    for n in range(3):
        d = inv.draft()
        assert inv.send(d).status_code == 200, n
    blocked = inv.send(inv.draft())
    assert blocked.status_code == 402 and blocked.json()["error"]["code"] == "PLAN_LIMIT"
    assert blocked.json()["error"]["limit"] == 3 and blocked.json()["error"]["used"] == 3
    me = sql("SELECT used FROM app.usage_counters WHERE key = 'invoices'")
    assert me[0]["used"] == 3  # the refused send was rolled back with everything else
    sql("INSERT INTO app.plan_grants (company_id, plan_code, source) SELECT id, 'pro', 'staff' FROM app.companies "
        "WHERE legal_name = 'Karachi Rice Mills'")  # fmt: skip
    assert inv.send(inv.draft()).status_code == 200


def test_a_failed_pdf_sends_nothing(inv: Inv, renderer: FakeRenderer) -> None:  # noqa: F811
    d = inv.draft()
    renderer.fail = True
    r = inv.send(d)
    assert r.status_code == 503 and r.json()["error"]["code"] == "PDF_FAILED"
    assert inv.get(d["id"], inv.o.store).json()["status"] == "draft"
    assert sql("SELECT count(*) AS n FROM app.invoice_sequences")[0]["n"] == 0  # no number was used up
    renderer.fail = False
    assert inv.send(d).json()["number"].endswith("-0001")


def test_public_verification_shows_a_few_facts_only(inv: Inv, renderer: FakeRenderer) -> None:  # noqa: F811
    d = inv.draft()
    sent = inv.send(d).json()
    page = renderer.pages[-1]
    token = page.split("/verify/invoice/")[1].split("<")[0].split('"')[0].strip()
    r = inv.c.get(f"/v1/public/invoice-verify/{token}")
    assert r.status_code == 200 and r.json()["number"] == sent["number"] and r.json()["valid"] is True
    assert set(r.json()) == {
        "valid",
        "status",
        "doc_type",
        "number",
        "seller_name",
        "issue_date",
        "currency",
        "total",
        "pdf_sha256",
    }
    assert inv.c.get("/v1/public/invoice-verify/" + "x" * 22).status_code == 404


def test_calculate_is_stateless_and_summary_is_per_currency(inv: Inv) -> None:
    r = inv.c.post("/v1/invoices/calculate", headers=inv.h(inv.o.store), json={
        "currency": "USD", "incoterm": "CIF", "freight": "50",
        "items": [{"description": "Rice", "quantity": "2", "unit": "MT", "unit_price": "10.50"}]})  # fmt: skip
    assert r.status_code == 200 and r.json()["total"] == "21.00" and r.json()["freight_allowed"] is False
    d = inv.draft("commercial")
    inv.send(d)
    s = inv.c.get("/v1/invoices/summary", headers=inv.h(inv.o.store)).json()
    assert s["currencies"] == [{"currency": "USD", "outstanding": "90500.00", "overdue": "0.00", "paid_this_month": "0.00"}] or \
        s["currencies"][0]["outstanding"].startswith("90500")  # fmt: skip
    eligible = inv.c.get("/v1/invoices/eligible-orders", headers=inv.h(inv.o.store)).json()["items"]
    assert eligible[0]["has_commercial"] is True and eligible[0]["has_proforma"] is False

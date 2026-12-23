"""Module 4, part 1: a deal becomes one order, with its plan, slots, milestones and tasks."""

from saudaro_api.jobs import chat_jobs
from tests.m2 import sql
from tests.m4 import Order, run_job, world  # noqa: F401
from tests.test_m3_rfq import World


def test_an_agreed_deal_becomes_one_order_with_everything_set_up(world: World) -> None:  # noqa: F811
    o = Order(world)
    d = o.detail()
    order = d["order"]
    assert order["number"].startswith("ORD-") and order["status"] == "confirmed" and order["my_side"] == "buyer"
    assert order["payment_terms"] == "TT_30_70" and order["total"] == "90500.00"
    assert [m["code"] for m in d["milestones"]] == [
        "confirmed",
        "payment_gate",
        "production",
        "inspection",
        "shipped",
        "delivered",
    ]
    assert d["milestones"][0]["status"] == "done" and d["milestones"][3]["status"] == "skipped"
    steps = o.steps()
    assert [s["percent"] for s in steps] == [30, 70] and sum(float(s["amount"]) for s in steps) == 90500.0
    assert steps[0]["status"] == "due" and steps[1]["status"] == "locked"
    assert d["documents"]["total"] >= 7
    # the same event again changes nothing
    sql("UPDATE app.outbox SET dispatched_at = NULL")
    assert run_job(chat_jobs.outbox_dispatch) == 1
    assert sql("SELECT count(*) AS n FROM app.orders")[0]["n"] == 1
    assert sql("SELECT count(*) AS n FROM app.payment_milestones")[0]["n"] == 2


def test_only_the_two_companies_see_the_order(world: World) -> None:  # noqa: F811
    o = Order(world)
    for path in ("", "/payments", "/documents", "/refunds", "/activity", "/review"):
        assert o.get(f"/v1/orders/{o.id}{path}", world.b).status_code == 404, path
    assert o.get("/v1/orders", world.b).json()["items"] == []
    assert o.get(f"/v1/orders/{o.id}", world.a).status_code == 200

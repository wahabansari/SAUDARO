"""Module 4 test world: an agreed deal turned into an order, with helpers for the buyer and the store."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from saudaro_api.db.session import Database
from saudaro_api.jobs import chat_jobs, order_jobs
from tests.apihelpers import Api
from tests.conftest import APP_URL, make_settings
from tests.m2 import Market, add_category, png, sql
from tests.test_m3_chat import Deal
from tests.test_m3_rfq import World

IBAN = "GB82WEST12345698765432"
HOLDER = "Karachi Rice Mills"
TERMS_30_40_30 = "T/T 30% advance, 40% after inspection, 30% against documents"


def run_job[T](factory: Callable[[Database], Awaitable[T]]) -> T:
    async def go() -> T:
        database = Database(APP_URL)
        try:
            return await factory(database)
        finally:
            await database.close()

    return asyncio.run(go())


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


class Order:
    """buyer / store a / store b (a stranger), with one order built from one accepted deal."""

    def __init__(self, w: World, terms: str = "T/T 30% advance, 70% against documents", **offer: Any) -> None:
        self.w = w
        self.c = w.c
        self.deal = Deal(w)
        revision = {"payment_terms": terms, **offer}
        r = self.c.patch(f"/v1/quotes/{self.deal.quote['id']}", json=revision, headers=w.h(w.a))
        assert r.status_code == 200, r.text
        # the store's own offer is pending: the buyer accepts it
        pending = self.deal.pending()
        accepted = self.deal.accept(w.buyer, pending)
        assert accepted.status_code in (200, 201), accepted.text
        order_jobs.install_handlers(make_settings())
        assert run_job(chat_jobs.outbox_dispatch) == 1
        rows = self.c.get("/v1/orders", headers=w.h(w.buyer)).json()["items"]
        self.id: str = rows[0]["id"]  # the newest first

    # --- plumbing
    def get(self, path: str, who: dict[str, Any]) -> Any:
        return self.c.get(path, headers=self.w.h(who))

    def post(self, path: str, who: dict[str, Any], json: Any = None, idem: bool = False) -> Any:
        return self.c.post(path, headers={**self.w.h(who), **(key() if idem else {})}, json=json)

    @property
    def buyer(self) -> dict[str, Any]:
        return self.w.buyer

    @property
    def store(self) -> dict[str, Any]:
        return self.w.a

    def detail(self, who: dict[str, Any] | None = None) -> dict[str, Any]:
        r = self.get(f"/v1/orders/{self.id}", who or self.buyer)
        assert r.status_code == 200, r.text
        return dict(r.json())

    def payments(self, who: dict[str, Any] | None = None) -> dict[str, Any]:
        r = self.get(f"/v1/orders/{self.id}/payments", who or self.buyer)
        assert r.status_code == 200, r.text
        return dict(r.json())

    def steps(self) -> list[dict[str, Any]]:
        return list(self.payments()["steps"])

    # --- files
    def stage(self, who: dict[str, Any], purpose: str, data: bytes | None = None, name: str = "receipt.png") -> str:
        r = self.c.post(
            f"/v1/uploads?purpose={purpose}",
            files={"file": (name, data or png(color=(len(self.c.cookies) % 200, 10, 10)), "image/png")},
            headers=self.w.h(who),
        )
        assert r.status_code == 201, r.text
        return str(r.json()["file_token"])

    # --- actions
    def share_details(self, holder: str = HOLDER, account: str = IBAN) -> Any:
        body = {
            "details": {"holder": holder, "bank": "West Bank", "account": account, "swift": "WESTGB22", "currency": "USD",
                        "country": "GB"},
        }  # fmt: skip
        return self.post(f"/v1/orders/{self.id}/payment-instructions", self.store, body, idem=True)

    def pay(self, step: dict[str, Any], amount: str | None = None, data: bytes | None = None) -> Any:
        token = self.stage(self.buyer, "proof", data)
        order = self.detail()["order"]
        body = {
            "kind": "transfer", "amount": amount or step["amount"], "currency": order["currency"],
            "paid_on": str(__import__("datetime").date.today()), "bank_reference": "TRX-1", "file_token": token,
        }  # fmt: skip
        return self.post(f"/v1/payment-steps/{step['id']}/proofs", self.buyer, body, idem=True)

    def decide(self, proof_id: str, decision: str = "received", **extra: Any) -> Any:
        return self.post(
            f"/v1/payment-proofs/{proof_id}/decision", self.store, {"decision": decision, **extra}, idem=True
        )

    def confirm_first_step(self) -> None:
        assert self.share_details().status_code == 201
        step = self.steps()[0]
        proof = self.pay(step)
        assert proof.status_code == 201, proof.text
        done = self.decide(proof.json()["id"])
        assert done.status_code == 200, done.text


@pytest.fixture
def world(api: Api) -> World:
    add_category("rice", "Rice")
    return World(Market(api))


@pytest.fixture(autouse=True)
def _no_handlers() -> Any:
    yield
    chat_jobs.HANDLERS.pop("deal.agreed", None)


__all__ = ["sql"]

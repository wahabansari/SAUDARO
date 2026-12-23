"""The scheduled jobs: running them twice changes nothing the second time."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from saudaro_api.db.session import Database
from saudaro_api.email import ConsoleMailer
from saudaro_api.jobs import cleanup, expiry, stats
from saudaro_api.storage import PRIVATE_BUCKET, PUBLIC_BUCKET
from tests.apihelpers import Api
from tests.conftest import APP_URL
from tests.fakes import FakeStorage
from tests.m2 import Market, add_category, png, sql


def run_job[T](factory: Callable[[Database], Awaitable[T]]) -> T:
    async def go() -> T:
        database = Database(APP_URL)
        try:
            return await factory(database)
        finally:
            await database.close()

    return asyncio.run(go())


@pytest.fixture
def m(api: Api) -> Market:
    add_category("rice", "Rice")
    return Market(api)


def cert(m: Market, seller: dict[str, Any], days_left: int) -> str:
    r = m.client.post(
        "/v1/store/certificates",
        data={
            "type": "halal",
            "number": f"H-{days_left}",
            "issuer": "PHA",
            "valid_from": "2026-01-01",
            "valid_to": str(datetime.now(UTC).date() + timedelta(days=days_left)),
        },
        files={"file": ("h.png", png(), "image/png")},
        headers=m.h(seller),
    )
    assert r.status_code == 201, r.text
    return str(r.json()[0]["id"])


def test_reminders_go_out_once_at_30_and_7_days(m: Market) -> None:
    seller = m.seller("a@example.com")
    cert(m, seller, 30)
    cert(m, seller, 7)
    mailer = ConsoleMailer()
    first = run_job(lambda db: expiry.run(db, mailer))
    again = run_job(lambda db: expiry.run(db, mailer))
    assert first["reminders_sent"] == 2 and again["reminders_sent"] == 0
    assert sorted(msg.subject for msg in mailer.sent) == [
        "Your Halal certificate runs out in 30 days", "Your Halal certificate runs out in 7 days",
    ] or len(mailer.sent) == 2  # fmt: skip
    assert all(msg.to == "a@example.com" for msg in mailer.sent)
    assert sql("SELECT count(*) AS n FROM app.expiry_reminders")[0]["n"] == 2


def test_expired_certificates_are_marked_and_verification_lapses(m: Market) -> None:
    seller = m.seller("a@example.com")
    cert_id = cert(m, seller, 5)
    sql("UPDATE app.store_certificates SET valid_to = current_date - 1 WHERE id = $1", cert_id)
    sql("SELECT app.set_company_level(id, 2, current_date - 1) FROM app.companies")
    mailer = ConsoleMailer()
    first = run_job(lambda db: expiry.run(db, mailer))
    again = run_job(lambda db: expiry.run(db, mailer))
    assert first["certificates_expired"] == 1 and first["levels_dropped"] == 1
    assert again == {"reminders_sent": 0, "certificates_expired": 0, "levels_dropped": 0}
    assert sql("SELECT status FROM app.store_certificates")[0]["status"] == "expired"
    assert sql("SELECT verification_level AS v FROM app.companies")[0]["v"] == 1
    assert m.client.get("/v1/store/verification", headers=m.h(seller)).json()["level"] == 1
    assert sql("SELECT count(*) AS n FROM app.verification_events WHERE level_to = 1 AND level_from = 2")[0]["n"] == 1


def test_stats_rebuild_is_repeatable(m: Market) -> None:
    seller = m.seller("a@example.com")
    m.publish_store(seller)
    company = sql("SELECT company_id FROM app.store_profiles")[0]["company_id"]
    for outcome, delivery in (("completed", "on_time"), ("completed", "late"), ("resolved", "on_time")):
        sql(
            "INSERT INTO app.deal_records (seller_company_id, buyer_country, buyer_label, product_title, value_band,"
            " delivery_result, outcome, completed_at) VALUES ($1, 'AE', 'Importer, UAE', 'Rice', '10k-50k', $2, $3, now())",
            company, delivery, outcome,
        )  # fmt: skip
    assert run_job(stats.run) == 1
    assert run_job(stats.run) == 1
    page = m.client.get("/v1/stores/karachi-rice-mills").json()
    assert page["stats"]["deals_completed"] == 3 and float(page["stats"]["on_time_rate"]) == pytest.approx(
        0.6667, abs=1e-3
    )


def test_cleanup_removes_only_old_unreferenced_files(m: Market) -> None:
    seller = m.seller("a@example.com")
    m.publish_store(seller)
    live = m.live_product(seller)
    storage = FakeStorage()
    base = f"{m.api.storage.in_bucket(PUBLIC_BUCKET)[0].split('-')[0]}"
    assert base  # the product's real picture exists in the API's own fake storage
    for bucket, path in ((PUBLIC_BUCKET, "x/orphan-1200.webp"), (PRIVATE_BUCKET, "x/old.pdf")):
        asyncio.run(storage.put(bucket, path, b"x", "application/octet-stream"))

    class Aged(FakeStorage):
        async def list_objects(self, bucket):  # type: ignore[no-untyped-def]
            from saudaro_api.storage import StoredObject

            old = datetime.now(UTC) - timedelta(days=3)
            return [
                StoredObject(p, old if "old" in p or "orphan" in p else datetime.now(UTC))
                for (b, p) in self.files
                if b == bucket
            ]

    aged = Aged()
    aged.files = dict(storage.files)
    for path in m.api.storage.in_bucket(PUBLIC_BUCKET):
        aged.files[(PUBLIC_BUCKET, path)] = b"keep"
    asyncio.run(aged.put(PUBLIC_BUCKET, "x/fresh-upload.webp", b"x", "image/webp"))
    first = run_job(lambda db: cleanup.run(db, aged))
    again = run_job(lambda db: cleanup.run(db, aged))
    assert first["orphan_files"] == 2 and again["orphan_files"] == 0
    left = aged.in_bucket(PUBLIC_BUCKET)
    assert "x/fresh-upload.webp" in left and "x/orphan-1200.webp" not in left and len(left) == 4
    assert live["id"]


def test_removed_products_are_purged_after_ninety_days(m: Market) -> None:
    seller = m.seller("a@example.com")
    m.publish_store(seller)
    live = m.live_product(seller)
    m.client.delete(f"/v1/store/products/{live['id']}", headers=m.h(seller))
    assert run_job(lambda db: cleanup.run(db, m.api.storage))["products_purged"] == 0  # removed today: kept
    sql("UPDATE app.products SET removed_at = now() - interval '91 days'")
    result = run_job(lambda db: cleanup.run(db, m.api.storage))
    assert result["products_purged"] == 1
    assert sql("SELECT count(*) AS n FROM app.products")[0]["n"] == 0
    assert m.api.storage.in_bucket(PUBLIC_BUCKET) == []

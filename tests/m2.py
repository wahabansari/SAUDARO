"""Helpers for Module 2 tests: files that are really images, direct database access, a seller with a published store."""

import asyncio
import io
from typing import Any

import asyncpg
import pikepdf
from PIL import Image

from tests.apihelpers import Api
from tests.conftest import ADMIN_TEST_DSN


def png(size: tuple[int, int] = (64, 48), color: tuple[int, int, int] = (200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def pdf(pages: int = 1) -> bytes:
    doc = pikepdf.new()
    for _ in range(pages):
        doc.add_blank_page()
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def sql(query: str, *args: Any) -> list[asyncpg.Record]:
    """Runs one statement as the superuser (set-up and assertions only; the API never gets this)."""

    async def run() -> list[asyncpg.Record]:
        conn = await asyncpg.connect(ADMIN_TEST_DSN)
        try:
            return list(await conn.fetch(query, *args))
        finally:
            await conn.close()

    return asyncio.run(run())


def add_category(slug: str, name: str, parent: str | None = None) -> str:
    parent_id = sql("SELECT id FROM app.categories WHERE slug = $1", parent)[0]["id"] if parent else None
    row = sql(
        "INSERT INTO app.categories (slug, name, parent_id) VALUES ($1, $2, $3) RETURNING id", slug, name, parent_id
    )
    return str(row[0]["id"])


def make_staff(email: str) -> None:
    sql("UPDATE app.profiles SET is_staff = true WHERE id = (SELECT id FROM app.profiles WHERE email = $1)", email)


class Market:
    def __init__(self, api: Api) -> None:
        self.api = api
        self.client = api.client

    def h(self, session: dict[str, Any]) -> dict[str, str]:
        return Api.bearer(session)

    def seller(
        self, email: str, company: str = "Karachi Rice Mills", *, store: bool = True, **over: Any
    ) -> dict[str, Any]:
        session = self.api.register(email, role="exporter", company_name=company, **over)
        if store:
            created = self.client.post(
                "/v1/store",
                json={
                    "display_name": company,
                    "country": "PK",
                    "city": "Karachi",
                    "about": "We mill and export rice.",
                    "main_products": "Basmati rice, sella rice",
                },
                headers=self.h(session),
            )
            assert created.status_code == 201, created.text
        return session

    def publish_store(self, session: dict[str, Any]) -> None:
        response = self.client.post("/v1/store/publish", headers=self.h(session))
        assert response.status_code == 200, response.text

    def product(self, session: dict[str, Any], title: str = "Super Kernel Basmati Rice", **over: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "title": title,
            "category_slug": "rice",
            "moq_qty": "1000",
            "moq_unit": "kg",
            "incoterms": ["FOB", "CIF"],
            "loading_port": "Karachi",
            "price_min": "1.10",
            "price_max": "1.40",
            "lead_time_min_days": 10,
            "lead_time_max_days": 20,
            "origin_country": "PK",
        }
        body.update(over)
        created = self.client.post("/v1/store/products", json=body, headers=self.h(session))
        assert created.status_code == 201, created.text
        return dict(created.json())

    def image(self, session: dict[str, Any], product_id: str, data: bytes | None = None) -> Any:
        return self.client.post(
            f"/v1/store/products/{product_id}/images",
            files={"file": ("rice.png", data or png(), "image/png")},
            headers=self.h(session),
        )

    def live_product(
        self, session: dict[str, Any], title: str = "Super Kernel Basmati Rice", **over: Any
    ) -> dict[str, Any]:
        """A published product with a picture, in a published store."""
        item = self.product(session, title, **over)
        assert self.image(session, item["id"]).status_code == 201
        done = self.client.post(f"/v1/store/products/{item['id']}/publish", headers=self.h(session))
        assert done.status_code == 200, done.text
        return dict(done.json())

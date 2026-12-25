"""Fill a development database with sample marketplace data: 8 category groups, 50 stores, 400 products and 8 open RFQs.

    uv run python scripts/seed_marketplace.py            # add the sample data (safe to run twice)
    uv run python scripts/seed_marketplace.py --wipe     # remove only what this script added
    uv run python scripts/seed_marketplace.py --with-images   # also upload 6 placeholder pictures to Supabase Storage

It connects as the migrator role (MIGRATION_DATABASE_URL in .env), because seeding writes trusted columns such as
the verification level. Everything it adds belongs to people with an email ending in @seed.saudaro.example.
It refuses to run when ENVIRONMENT=production.
"""

import argparse
import asyncio
import contextlib
import os
import random
import re
import uuid
from typing import Any

import asyncpg
from dotenv import dotenv_values

SEED_DOMAIN = "seed.saudaro.example"
RNG = random.Random(20261223)  # noqa: S311 - sample data only; the same every run

CATEGORIES: dict[str, list[str]] = {
    "Rice and grains": ["Basmati rice", "Non-basmati rice", "Wheat and flour"],
    "Textiles and apparel": ["Cotton fabric", "Denim", "Knitwear", "Home textiles"],
    "Leather goods": ["Leather jackets", "Gloves", "Footwear"],
    "Surgical and medical": ["Surgical instruments", "Dental instruments"],
    "Spices and salt": ["Pink salt", "Whole spices", "Chilli and turmeric"],
    "Fruits and vegetables": ["Fresh fruit", "Dried fruit", "Citrus"],
    "Sports goods": ["Footballs", "Sportswear"],
    "Stone and minerals": ["Marble", "Onyx and granite"],
}
PARENT_OF = {child: parent for parent, children in CATEGORIES.items() for child in children}
# The first stores are named like the design, so the home page reads like the mock-up.
NAMED_STORES = [
    ("Al Noor Rice Mills", "PK", "Karachi", "Rice and grains"),
    ("Lahore Knit Works", "PK", "Lahore", "Textiles and apparel"),
    ("Sialkot Surgical Co.", "PK", "Sialkot", "Surgical and medical"),
    ("Khewra Mineral Traders", "PK", "Lahore", "Spices and salt"),
    ("Peshawar Leather House", "PK", "Lahore", "Leather goods"),
    ("Multan Orchards", "PK", "Lahore", "Fruits and vegetables"),
]
# (product, quantity, unit, category, destination country, port, incoterm, days until quotes close)
SAMPLE_RFQS = [
    ("Basmati rice 1121, steam", 100, "tonne", "Rice and grains", "AE", "Jebel Ali", "CIF", 3),
    ("Cotton knit fabric", 20000, "kg", "Textiles and apparel", "TR", "Istanbul", "FOB", 6),
    ("Surgical scissors, CE marked", 5000, "pcs", "Surgical and medical", "DE", "Hamburg", "CIP", 2),
    ("Pink salt, food grade", 40, "tonne", "Spices and salt", "LK", "Colombo", "CFR", 9),
    ("Leather gloves, lined", 3000, "pcs", "Leather goods", "CA", "Toronto", "FCA", 5),
    ("Frozen shrimp 21/25", 18, "tonne", "Fruits and vegetables", "KR", "Busan", "CIF", 4),
    ("Football, match grade", 8000, "pcs", "Sports goods", "SA", "Jeddah", "FOB", 7),
    ("White marble slabs", 60, "tonne", "Stone and minerals", "EG", "Alexandria", "CFR", 8),
]
COUNTRIES = [
    ("PK", "Karachi"),
    ("PK", "Lahore"),
    ("PK", "Sialkot"),
    ("IN", "Mumbai"),
    ("TR", "Istanbul"),
    ("VN", "Hanoi"),
    ("EG", "Cairo"),
]
NOUNS = [
    "Premium",
    "Export Grade",
    "Bulk",
    "Organic",
    "Handmade",
    "Classic",
    "Industrial",
    "Fresh",
    "Select",
    "Heavy Duty",
]
INCOTERMS = ["FOB", "CIF", "EXW", "CFR", "DAP"]
UNITS = ["kg", "ton", "piece", "meter", "carton"]
CERT_CODES = ["halal", "haccp", "iso22000", "ce"]


def load_url() -> str:
    env = {**dotenv_values(".env"), **os.environ}
    if env.get("ENVIRONMENT") == "production":
        raise SystemExit("Refusing to seed a production database.")
    url = env.get("MIGRATION_DATABASE_URL")
    if not url:
        raise SystemExit("Set MIGRATION_DATABASE_URL in .env (the migrator connection).")
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def wipe(conn: asyncpg.Connection) -> None:
    ids = await conn.fetch(
        "SELECT DISTINCT m.company_id FROM app.company_members m JOIN app.profiles p ON p.id = m.user_id WHERE p.email LIKE $1",
        f"%@{SEED_DOMAIN}",
    )
    company_ids = [r["company_id"] for r in ids]
    rows = await conn.fetch(
        "SELECT id FROM app.threads WHERE seller_company_id = ANY($1) OR buyer_company_id = ANY($1)", company_ids
    )
    threads = [r["id"] for r in rows]  # sample chats (scripts/seed_chats.py) must go before their companies
    for table in ("messages", "thread_events", "thread_members", "deals", "offers", "thread_attachments", "sample_requests"):
        await conn.execute(f"DELETE FROM app.{table} WHERE thread_id = ANY($1)", threads)  # noqa: S608 - fixed names
    await conn.execute("DELETE FROM app.threads WHERE id = ANY($1)", threads)
    await conn.execute("DELETE FROM app.rfqs WHERE buyer_company_id = ANY($1)", company_ids)
    await conn.execute("DELETE FROM app.companies WHERE id = ANY($1)", company_ids)
    await conn.execute("DELETE FROM app.profiles WHERE email LIKE $1", f"%@{SEED_DOMAIN}")
    await conn.execute("DELETE FROM app.categories WHERE slug LIKE 'seed-%'")
    print(f"Removed {len(company_ids)} seeded stores and their products.")


async def seed_categories(conn: asyncpg.Connection) -> list[tuple[str, str]]:
    """Returns (category id, slug) of the sub-categories."""
    leaves: list[tuple[str, str]] = []
    for order, (parent, children) in enumerate(CATEGORIES.items()):
        parent_slug = "seed-" + parent.lower().replace(" & ", "-").replace(" ", "-")
        parent_id = await conn.fetchval(
            "INSERT INTO app.categories (slug, name, sort_order) VALUES ($1, $2, $3)"
            " ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            parent_slug, parent, order,
        )  # fmt: skip
        for child_order, child in enumerate(children):
            slug = "seed-" + child.lower().replace(" & ", "-").replace(" ", "-")
            child_id = await conn.fetchval(
                "INSERT INTO app.categories (slug, name, parent_id, sort_order) VALUES ($1, $2, $3, $4)"
                " ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id",
                slug, child, parent_id, child_order,
            )  # fmt: skip
            leaves.append((str(child_id), child))
    return leaves


async def seed_store(conn: asyncpg.Connection, n: int, leaves: list[tuple[str, str]], images: int) -> int:
    country, city = RNG.choice(COUNTRIES)
    name = f"{RNG.choice(['Royal', 'Crescent', 'Golden', 'Delta', 'Indus', 'Falcon', 'Pearl', 'Summit'])} {RNG.choice(['Exports', 'Traders', 'Mills', 'Industries', 'Overseas'])} {n:02d}"
    own_leaves = leaves
    if n <= len(NAMED_STORES):
        name, country, city, parent = NAMED_STORES[n - 1]
        own_leaves = [leaf for leaf in leaves if PARENT_OF.get(leaf[1]) == parent]
    user_id, company_id = uuid.uuid4(), uuid.uuid4()
    await conn.execute(
        "INSERT INTO app.profiles (id, full_name, email) VALUES ($1, $2, $3)",
        user_id,
        f"Owner {n:02d}",
        f"owner{n:02d}@{SEED_DOMAIN}",
    )
    await conn.execute(
        "INSERT INTO app.companies (id, legal_name, kind, country, city, business_type) VALUES ($1, $2, 'exporter', $3, $4, $5)",
        company_id, name, country, city, RNG.choice(["manufacturer", "trading"]),
    )  # fmt: skip
    await conn.execute(
        "INSERT INTO app.company_members (company_id, user_id, role) VALUES ($1, $2, 'owner')", company_id, user_id
    )
    level = RNG.choices([1, 2, 3], weights=[5, 3, 2])[0]
    await conn.execute(
        "SELECT app.set_company_level($1, $2, $3)", company_id, level, None if level == 1 else _next_year()
    )
    slug = re.sub(r"[^a-z0-9-]+", "", name.lower().replace(" ", "-"))
    await conn.execute(
        "INSERT INTO app.store_profiles (company_id, slug, display_name, about, city, country, main_products, status, published_at)"
        " VALUES ($1, $2, $3, $4, $5, $6, $7, 'published', now() - make_interval(days => $8))",
        company_id, slug, name, f"{name} is a family business exporting since {RNG.randint(1985, 2018)}.", city, country,
        ", ".join(RNG.sample([c[1] for c in own_leaves], min(3, len(own_leaves)))), RNG.randint(1, 400),
    )  # fmt: skip
    for _ in range(8):
        await seed_product(conn, company_id, own_leaves, images)
    return level


async def seed_rfqs(conn: asyncpg.Connection, leaves: list[tuple[str, str]]) -> int:
    """Three importer companies with open requests, so the board and the home page have something to show."""
    by_parent: dict[str, str] = {}
    for leaf_id, leaf_name in leaves:
        by_parent.setdefault(PARENT_OF[leaf_name], leaf_id)
    buyers = []
    for n, (name, country) in enumerate(
        (("Gulf Trade Partners", "AE"), ("Anatolia Imports", "TR"), ("Rhein Handels GmbH", "DE")), 1
    ):
        user_id, company_id = uuid.uuid4(), uuid.uuid4()
        await conn.execute(
            "INSERT INTO app.profiles (id, full_name, email) VALUES ($1, $2, $3)",
            user_id,
            f"Buyer {n}",
            f"buyer{n:02d}@{SEED_DOMAIN}",
        )
        await conn.execute(
            "INSERT INTO app.companies (id, legal_name, kind, country, business_type) VALUES ($1, $2, 'importer', $3, 'trading')",
            company_id, name, country,
        )  # fmt: skip
        await conn.execute(
            "INSERT INTO app.company_members (company_id, user_id, role) VALUES ($1, $2, 'owner')", company_id, user_id
        )
        buyers.append((company_id, user_id))
    for n, (product, qty, unit, parent, dest, port, incoterm, days) in enumerate(SAMPLE_RFQS):
        company_id, user_id = buyers[n % len(buyers)]
        await conn.execute(
            "INSERT INTO app.rfqs (buyer_company_id, created_by, status, number, product_name, category_id, quantity, unit,"
            " incoterm, dest_country, dest_port, quotes_due_at, visibility, published_at)"
            " VALUES ($1, $2, 'open', app.next_rfq_number(), $3, $4, $5, $6, $7, $8, $9, now() + make_interval(days => $10),"
            " 'verified', now() - make_interval(hours => $11))",
            company_id, user_id, product, by_parent[parent], qty, unit, incoterm, dest, port, days, n * 5 + 2,
        )  # fmt: skip
    return len(SAMPLE_RFQS)


def _next_year() -> Any:
    import datetime

    return datetime.date.today() + datetime.timedelta(days=365)


async def seed_product(
    conn: asyncpg.Connection, company_id: uuid.UUID, leaves: list[tuple[str, str]], images: int
) -> None:
    category_id, category = RNG.choice(leaves)
    title = f"{RNG.choice(NOUNS)} {category} {RNG.randint(100, 999)}"
    low = round(RNG.uniform(0.5, 40), 2)
    lead_low = RNG.choice([5, 10, 15, 20])
    product_id = await conn.fetchval(
        "INSERT INTO app.products (company_id, category_id, slug, title, summary, description, status, moq_qty, moq_unit,"
        " incoterms, loading_port, lead_time_min_days, lead_time_max_days, price_currency, price_min, price_max,"
        " price_negotiable, samples_available, accepts_lc, origin_country, published_at)"
        " SELECT $1, $2, lower(regexp_replace($3, '[^A-Za-z0-9]+', '-', 'g')) || '-' || substr(md5(random()::text), 1, 4),"
        " $3, $4, $5, 'published', $6, $7, $8, $9, $10, $11, 'USD', $12, $13, $14, $15, $16,"
        " (SELECT country FROM app.companies WHERE id = $1), now() - make_interval(days => $17) RETURNING id",
        company_id, category_id, title, f"{category} for export buyers.", f"{title}. Packed for sea freight. Samples on request.",
        RNG.choice([100, 500, 1000, 5000]), RNG.choice(UNITS), RNG.sample(INCOTERMS, 2), RNG.choice(["Karachi", "Port Qasim", "Mumbai"]),
        lead_low, lead_low + RNG.choice([5, 10]), low, round(low * RNG.uniform(1.05, 1.5), 2),
        RNG.random() < 0.4, RNG.random() < 0.5, RNG.random() < 0.3, RNG.randint(1, 200),
    )  # fmt: skip
    for position, (qty, price) in enumerate(((1000, low * 1.2), (5000, low * 1.1), (20000, low))):
        await conn.execute(
            "INSERT INTO app.product_price_tiers (product_id, min_qty, max_qty, unit_price) VALUES ($1, $2, $3, $4)",
            product_id, qty, (qty * 5 - 1) if position < 2 else None, round(price, 2),
        )  # fmt: skip
    for order, (label, value) in enumerate((("Grade", "A"), ("Origin", "Pakistan"), ("Shelf life", "24 months"))):
        await conn.execute(
            "INSERT INTO app.product_specs (product_id, label, value, sort_order) VALUES ($1, $2, $3, $4)",
            product_id,
            label,
            value,
            order,
        )
    if images:
        await conn.execute(
            "INSERT INTO app.product_images (product_id, storage_path, width, height) VALUES ($1, $2, 1200, 900)",
            product_id, f"seed/{RNG.randint(1, images)}",
        )  # fmt: skip
    if RNG.random() < 0.3:
        await conn.execute(
            "INSERT INTO app.product_certifications (product_id, certification_type_id)"
            " SELECT $1, id FROM app.certification_types WHERE code = $2",
            product_id, RNG.choice(CERT_CODES),
        )  # fmt: skip


async def upload_placeholders() -> int:
    import httpx
    from PIL import Image

    from saudaro_api import media
    from saudaro_api.config import get_settings
    from saudaro_api.storage import PUBLIC_BUCKET, StorageUnavailable, SupabaseStorage

    colours = [(180, 60, 50), (60, 120, 180), (80, 160, 90), (200, 150, 40), (130, 90, 170), (90, 90, 90)]
    async with httpx.AsyncClient() as client:
        storage = SupabaseStorage(client, get_settings())
        for n, colour in enumerate(colours, start=1):
            import io

            raw = io.BytesIO()
            Image.new("RGB", (1200, 900), colour).save(raw, format="PNG")
            for side, blob in media.process_image(raw.getvalue()).variants.items():
                with contextlib.suppress(StorageUnavailable):  # already uploaded on an earlier run
                    await storage.put(PUBLIC_BUCKET, f"seed/{n}-{side}.webp", blob, "image/webp")
    return len(colours)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wipe", action="store_true")
    parser.add_argument("--with-images", action="store_true")
    parser.add_argument("--stores", type=int, default=50)
    args = parser.parse_args()
    conn = await asyncpg.connect(load_url(), statement_cache_size=0)
    try:
        await wipe(conn)  # always start clean, so running twice never doubles the data
        if args.wipe:
            return
        images = await upload_placeholders() if args.with_images else 0
        async with conn.transaction():
            leaves = await seed_categories(conn)
            levels = [await seed_store(conn, n, leaves, images) for n in range(1, args.stores + 1)]
            rfqs = await seed_rfqs(conn, leaves)
        print(f"Added {len(leaves)} categories, {len(levels)} stores, {len(levels) * 8} products, {rfqs} open RFQs.")
        print("Open http://localhost:8000/docs and try GET /v1/products, /v1/stores and /v1/categories.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())

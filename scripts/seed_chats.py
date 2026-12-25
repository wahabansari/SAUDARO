"""Add sample conversations so the chat screens have something to show.

    uv run python scripts/seed_chats.py --company "Al Noor Foods"   # add 5 conversations to that company
    uv run python scripts/seed_chats.py --wipe                      # remove the sample conversations

The company must already exist (the one you signed up with). The other side is always a seeded store
(run scripts/seed_marketplace.py first). Only threads between your company and seeded stores are touched.
It connects as the migrator role and refuses to run when ENVIRONMENT=production.
"""

import argparse
import asyncio
import os
from datetime import UTC, datetime, timedelta

import asyncpg
from dotenv import dotenv_values

SEED_DOMAIN = "seed.saudaro.example"
NOW = datetime.now(UTC)

# who: "b" buyer (you), "s" seller
SCRIPTS = [
    {
        "hours": 70,
        "msgs": [
            ("b", "Hello, we are interested in your basmati rice. Is the 1121 steam grade available for the next shipment?"),
            ("s", "Welcome. Yes, 1121 steam is in stock. Moisture 12%, average grain length 8.3 mm after cooking."),
            ("b", "Great. Can you quote 100 tonnes CIF Jebel Ali with 30 days credit?"),
            ("s", "Credit is not possible for a first order. We can do 30% advance and 70% against documents. Here is our offer."),
        ],
        "offer": {"by": "s", "price": 925, "qty": 100, "unit": "tonne", "incoterm": "CIF", "port": "Jebel Ali",
                  "terms": "30% advance, 70% against documents", "lead": 21, "status": "countered",
                  "note": "Price valid for 7 days. Packing 25 kg PP bags."},
        "counter": {"by": "b", "price": 890, "qty": 100, "unit": "tonne", "incoterm": "CIF", "port": "Jebel Ali",
                    "terms": "30% advance, 70% against documents", "lead": 21, "status": "pending",
                    "note": "Can you come down a little? We plan regular orders."},
        "after": [("s", "Let me check with the mill and come back to you tomorrow.")],
    },
    {
        "hours": 50,
        "msgs": [
            ("b", "Do you have a CE certificate for the surgical scissors?"),
            ("s", "Yes, valid until 2028. We can share the PDF after the order is confirmed."),
            ("b", "Please send a sample first. We need 5 pieces for testing."),
            ("s", "Sample request received. We will ship by courier within 3 working days."),
        ],
        "offer": None,
        "after": [("b", "Thank you. Waiting for the tracking number.")],
    },
    {
        "hours": 30,
        "msgs": [
            ("b", "We need 40 tonnes of food grade pink salt for Colombo. What is your best price?"),
            ("s", "For 40 tonnes, 118 USD per tonne CFR Colombo. Fine grade, 99.2% purity."),
            ("b", "Accepted. Please send the formal offer."),
        ],
        "offer": {"by": "s", "price": 118, "qty": 40, "unit": "tonne", "incoterm": "CFR", "port": "Colombo",
                  "terms": "Letter of credit at sight", "lead": 14, "status": "accepted",
                  "note": "Includes lab certificate for each lot."},
        "after": [("s", "Thank you for the order. We start packing this week."), ("b", "Perfect. We will send the payment details by invoice.")],
        "deal": True,
    },
    {
        "hours": 8,
        "msgs": [
            ("b", "Good morning. Can you supply cotton knit fabric 180 GSM in 20,000 kg?"),
            ("s", "Good morning. We can. Please tell us the colours and the width you need."),
        ],
        "offer": None,
        "after": [],
    },
    {
        "hours": 2,
        "msgs": [
            ("s", "Hi, we saw your RFQ for leather gloves. We can supply lined gloves in 3,000 pairs."),
            ("b", "Thanks. What is the lead time and the price per pair FCA?"),
        ],
        "offer": {"by": "s", "price": 6.4, "qty": 3000, "unit": "pcs", "incoterm": "FCA", "port": "Lahore",
                  "terms": "50% advance, 50% before shipment", "lead": 28, "status": "pending",
                  "note": "Sizes S to XL, black or brown."},
        "after": [],
    },
]


def load_url() -> str:
    env = {**dotenv_values(".env"), **os.environ}
    if env.get("ENVIRONMENT") == "production":
        raise SystemExit("Refusing to seed a production database.")
    url = env.get("MIGRATION_DATABASE_URL")
    if not url:
        raise SystemExit("Set MIGRATION_DATABASE_URL in .env (the migrator connection).")
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def seed_companies(conn: asyncpg.Connection) -> list[str]:
    rows = await conn.fetch(
        "SELECT DISTINCT m.company_id FROM app.company_members m JOIN app.profiles p ON p.id = m.user_id WHERE p.email LIKE $1",
        f"%@{SEED_DOMAIN}",
    )
    return [r["company_id"] for r in rows]


async def wipe(conn: asyncpg.Connection) -> None:
    seeded = await seed_companies(conn)
    rows = await conn.fetch(
        "SELECT id FROM app.threads WHERE seller_company_id = ANY($1) OR buyer_company_id = ANY($1)", seeded
    )
    threads = [r["id"] for r in rows]
    for table in ("messages", "thread_events", "thread_members", "deals", "offers", "thread_attachments", "sample_requests"):
        await conn.execute(f"DELETE FROM app.{table} WHERE thread_id = ANY($1)", threads)  # noqa: S608 - fixed names
    await conn.execute("DELETE FROM app.threads WHERE id = ANY($1)", threads)
    print(f"Removed {len(threads)} sample conversations.")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--company", default="Al Noor Foods")
    parser.add_argument("--wipe", action="store_true")
    args = parser.parse_args()
    conn = await asyncpg.connect(load_url(), statement_cache_size=0)
    try:
        await wipe(conn)
        if args.wipe:
            return
        # Every account of that company gets the conversations, so whichever login you use shows them.
        mine = await conn.fetch(
            "SELECT c.id AS company_id, m.user_id FROM app.companies c JOIN app.company_members m ON m.company_id = c.id "
            "JOIN app.profiles p ON p.id = m.user_id WHERE c.legal_name ILIKE $1 AND p.email NOT LIKE $2 "
            "ORDER BY c.id, m.role = 'owner' DESC",
            f"%{args.company}%", f"%@{SEED_DOMAIN}",
        )
        if not mine:
            raise SystemExit(f"No company matching '{args.company}'. Sign up first, or pass --company.")
        sellers = await conn.fetch(
            "SELECT c.id AS company_id, m.user_id, c.legal_name FROM app.companies c JOIN app.company_members m ON m.company_id = c.id "
            "WHERE c.id = ANY($1) AND c.kind = 'exporter' ORDER BY c.legal_name LIMIT 5",
            await seed_companies(conn),
        )
        if len(sellers) < len(SCRIPTS):
            raise SystemExit("Run scripts/seed_marketplace.py first: not enough seeded stores.")
        async with conn.transaction():
            companies: dict[str, list[str]] = {}
            for row in mine:
                companies.setdefault(row["company_id"], []).append(row["user_id"])
            for company_id, users in companies.items():
                me = {"company_id": company_id, "user_id": users[0], "all": users}
                for spec, seller in zip(SCRIPTS, sellers, strict=False):
                    await add_thread(conn, me, seller, spec)
        print(f"Added {len(SCRIPTS) * len(companies)} conversations for {len(mine)} account(s) of {args.company}. Open /negotiations or the chat panel.")
    finally:
        await conn.close()


async def add_thread(conn: asyncpg.Connection, me: dict, seller: asyncpg.Record, spec: dict) -> None:
    product = await conn.fetchval("SELECT id FROM app.products WHERE company_id = $1 ORDER BY created_at LIMIT 1", seller["company_id"])
    start = NOW - timedelta(hours=spec["hours"])
    tid = await conn.fetchval(
        "INSERT INTO app.threads (kind, product_id, buyer_company_id, seller_company_id, status, created_at, updated_at) "
        "VALUES ('product', $1, $2, $3, 'open', $4, $4) RETURNING id",
        product, me["company_id"], seller["company_id"], start,
    )
    who = {"b": (me["user_id"], me["company_id"]), "s": (seller["user_id"], seller["company_id"])}
    at = start
    last = 0

    async def say(side: str, text: str) -> int:
        nonlocal at
        at += timedelta(minutes=17)
        user_id, company_id = who[side]
        return await conn.fetchval(
            "INSERT INTO app.messages (thread_id, sender_user_id, sender_company_id, type, body, created_at) "
            "VALUES ($1, $2, $3, 'text', $4, $5) RETURNING id",
            tid, user_id, company_id, text, at,
        )

    async def offer(o: dict, parent: str | None = None) -> str:
        nonlocal at, last
        at += timedelta(minutes=9)
        user_id, company_id = who[o["by"]]
        oid = await conn.fetchval(
            "INSERT INTO app.offers (thread_id, from_company_id, created_by, parent_offer_id, price, currency, qty, unit, incoterm, port, "
            "payment_terms, lead_time_days, valid_until, note, status, created_at, updated_at) "
            "VALUES ($1,$2,$3,$4,$5,'USD',$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$15) RETURNING id",
            tid, company_id, user_id, parent, o["price"], o["qty"], o["unit"], o["incoterm"], o["port"], o["terms"], o["lead"],
            NOW + timedelta(days=7), o["note"], o["status"], at,
        )
        last = await conn.fetchval(
            "INSERT INTO app.messages (thread_id, sender_user_id, sender_company_id, type, offer_id, created_at) "
            "VALUES ($1,$2,$3,'offer',$4,$5) RETURNING id",
            tid, user_id, company_id, oid, at,
        )
        return oid

    for side, text in spec["msgs"]:
        last = await say(side, text)
    first_offer = None
    if spec.get("offer"):
        first_offer = await offer(spec["offer"])
        if spec.get("counter"):
            await offer(spec["counter"], first_offer)
    for side, text in spec.get("after", []):
        last = await say(side, text)
    if spec.get("deal") and first_offer:
        o = spec["offer"]
        deal_id = await conn.fetchval(
            "INSERT INTO app.deals (thread_id, offer_id, buyer_company_id, seller_company_id, product_title, qty, unit, price, currency, "
            "incoterm, port, payment_terms, lead_time_days, total, agreed_at) "
            "VALUES ($1,$2,$3,$4,'Pink salt, food grade',$5,$6,$7,'USD',$8,$9,$10,$11,$12,$13) RETURNING id",
            tid, first_offer, me["company_id"], seller["company_id"], o["qty"], o["unit"], o["price"], o["incoterm"], o["port"],
            o["terms"], o["lead"], o["qty"] * o["price"], at,
        )
        await conn.execute("UPDATE app.threads SET status = 'deal', deal_id = $2 WHERE id = $1", tid, deal_id)
    await conn.execute("UPDATE app.threads SET last_message_id = $2, last_message_at = $3, updated_at = $3 WHERE id = $1", tid, last, at)
    # The newest two conversations stay unread for you, so the unread dot and badge show.
    unread = spec["hours"] <= 8
    members = [(u, me["company_id"], 0 if unread else last) for u in me["all"]]
    members.append((seller["user_id"], seller["company_id"], last))
    for user_id, company_id, read in members:
        await conn.execute(
            "INSERT INTO app.thread_members (thread_id, user_id, company_id, last_read_message_id) VALUES ($1,$2,$3,$4)",
            tid, user_id, company_id, read,
        )

if __name__ == "__main__":
    asyncio.run(main())

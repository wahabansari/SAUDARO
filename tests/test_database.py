import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import audit
from saudaro_api.db.session import Database
from tests.conftest import APP_PASSWORD, HOST, TEST_DB

pytestmark = pytest.mark.asyncio

TABLES = {
    "profiles",
    "companies",
    "company_members",
    "invitations",
    "notification_preferences",
    "audit_log",
    "rate_limits",
    "fx_rates",
}
MODULE2_TABLES = {
    "categories", "certification_types", "store_profiles", "products", "product_price_tiers", "product_specs",
    "product_images", "product_certifications", "product_faqs", "product_documents", "product_history",
    "store_certificates", "verification_applications", "verification_documents", "verification_events",
    "store_stats", "deal_records", "reviews", "saved_stores", "saved_products", "compare_sets", "compare_items",
    "reports", "store_daily_stats", "expiry_reminders",
}  # fmt: skip
MODULE3_TABLES = {
    "rfqs", "rfq_attachments", "rfq_invites", "rfq_matches", "rfq_questions", "rfq_events", "quotations",
    "quotation_versions", "rfq_counters",
    "threads", "thread_members", "messages", "thread_attachments", "thread_events", "blocks", "offers", "deals",
    "idempotency_keys", "outbox", "sample_requests", "sample_delivery", "notifications", "email_outbox",
    "reminders_sent",
}  # fmt: skip
MODULE4_TABLES = {
    "number_counters", "orders", "order_milestones", "order_events", "order_tasks", "shipments",
    "company_payment_settings", "payment_instructions", "payment_milestones", "payment_proofs", "refunds",
    "order_documents", "order_document_files", "order_document_issues", "disputes", "dispute_evidence",
    "dispute_events", "dispute_proposals", "order_reviews", "review_replies", "user_reauth",
}  # fmt: skip
MODULE5_TABLES = {
    "brand_assets",
    "company_invoice_settings",
    "email_suppressions",
    "history_claims",
    "history_files",
    "import_jobs",
    "import_rows",
    "invoice_events",
    "invoice_items",
    "invoice_recipients",
    "invoice_reminders",
    "invoice_sequences",
    "invoices",
    "plan_events",
    "plan_grants",
    "plan_requests",
    "plans",
    "referral_codes",
    "referral_invitations",
    "referral_rewards",
    "store_share_settings",
    "store_visit_daily",
    "usage_counters",
    "visit_seen",
}
MODULE6_TABLES = {
    "site_settings", "fx_history", "user_consents", "incoterms", "hs_groups", "hs_parents", "hs_codes", "hs_aliases",
    "hs_notes", "tariff_countries", "tariff_rates", "ports", "container_types", "units", "glossary_terms", "faq_items",
    "help_topics", "help_articles", "help_search_misses", "content_sync_runs", "calc_prefills",
    "landed_cost_estimates", "tool_usage_daily", "tool_seen", "support_tickets", "support_attachments",
    "content_feedback", "feedback_seen",
}  # fmt: skip
MFA_TABLES = {
    "mfa_factors",
    "mfa_recovery_codes",
    "security_events",
    "mfa_attempts",
    "company_settings",
    "auth_sessions",
}
TABLES = TABLES | MFA_TABLES | MODULE2_TABLES | MODULE3_TABLES | MODULE4_TABLES | MODULE5_TABLES | MODULE6_TABLES
NEW_COMPANY = "INSERT INTO app.companies (legal_name, kind, country) VALUES (:n, 'both', 'PK') RETURNING id"


async def test_every_table_exists_with_forced_rls(admin: asyncpg.Connection, database_ready: bool) -> None:
    rows = await admin.fetch(
        "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'app' AND c.relkind = 'r'"
    )
    assert {r["relname"] for r in rows} == TABLES
    assert all(r["relrowsecurity"] and r["relforcerowsecurity"] for r in rows)


async def test_only_the_two_named_users_have_policies(admin: asyncpg.Connection, database_ready: bool) -> None:
    roles = {r["roles"][0] for r in await admin.fetch("SELECT roles FROM pg_policies WHERE schemaname = 'app'")}
    assert roles == {"saudaro_app", "saudaro_migrator"}


async def test_runtime_user_can_write_app_tables(session: AsyncSession) -> None:
    await session.execute(text("INSERT INTO app.fx_rates (quote, rate, as_of, source) VALUES ('USD', 1, now(), 't')"))
    assert (await session.execute(text("SELECT count(*) FROM app.fx_rates"))).scalar() == 1


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT count(*) FROM app.audit_log",
        "UPDATE app.audit_log SET action = 'x'",
        "DELETE FROM app.audit_log",
        "TRUNCATE app.audit_log",
    ],
)
async def test_audit_log_is_append_only_for_the_runtime_user(db: Database, statement: str) -> None:
    async with db.sessionmaker() as s, s.begin():
        await audit.write(s, audit.LOGIN_FAILURE, request_id="r1", metadata={"reason": "bad_password"})
    with pytest.raises(DBAPIError):
        async with db.sessionmaker() as s, s.begin():
            await s.execute(text(statement))


@pytest.mark.parametrize(
    "statement",
    ["CREATE TABLE app.sneaky (id int)", "ALTER TABLE app.companies ADD COLUMN x int", "DROP TABLE app.fx_rates"],
)
async def test_runtime_user_cannot_change_the_schema(db: Database, statement: str) -> None:
    with pytest.raises(DBAPIError):
        async with db.sessionmaker() as s, s.begin():
            await s.execute(text(statement))


@pytest.mark.parametrize(
    "values",
    [
        "('A', 'importer', 'PK', NULL)",  # name too short
        "('Acme Ltd', 'broker', 'PK', NULL)",  # unknown kind
        "('Acme Ltd', 'both', 'pk', NULL)",  # country must be upper case
        "('Acme Ltd', 'both', 'PK', 'ftp://x.example')",  # website must be http(s)
    ],
)
async def test_database_enforces_company_limits(session: AsyncSession, values: str) -> None:
    sql = f"INSERT INTO app.companies (legal_name, kind, country, website) VALUES {values}"  # noqa: S608
    with pytest.raises(DBAPIError):
        async with session.begin_nested():
            await session.execute(text(sql))


async def test_invitation_can_never_be_for_an_owner(session: AsyncSession) -> None:
    company = (await session.execute(text(NEW_COMPANY), {"n": "Acme Ltd"})).scalar_one()
    with pytest.raises(DBAPIError):
        async with session.begin_nested():
            await session.execute(
                text(
                    "INSERT INTO app.invitations (company_id, email, role, token_hash, invited_by, expires_at) "
                    "VALUES (:c, 'a@example.test', 'owner', repeat('a', 64), gen_random_uuid(), now())"
                ),
                {"c": company},
            )


async def test_a_user_has_one_active_membership(session: AsyncSession) -> None:
    first = (await session.execute(text(NEW_COMPANY), {"n": "One Ltd"})).scalar_one()
    second = (await session.execute(text(NEW_COMPANY), {"n": "Two Ltd"})).scalar_one()
    user = "11111111-1111-1111-1111-111111111111"
    insert = "INSERT INTO app.company_members (company_id, user_id, role) VALUES (:c, :u, :r)"
    await session.execute(text(insert), {"c": first, "u": user, "r": "owner"})
    with pytest.raises(DBAPIError):
        async with session.begin_nested():
            await session.execute(text(insert), {"c": second, "u": user, "r": "viewer"})


async def test_runtime_login_works_only_with_its_password(database_ready: bool) -> None:
    with pytest.raises(asyncpg.InvalidPasswordError):
        await asyncpg.connect(f"postgresql://saudaro_app:wrong@{HOST}/{TEST_DB}")
    conn = await asyncpg.connect(f"postgresql://saudaro_app:{APP_PASSWORD}@{HOST}/{TEST_DB}")
    await conn.close()


# ---- Module 2: what the runtime user must not be able to write, whatever the code does ----
LOCKED_WRITES = [
    "UPDATE app.companies SET verification_level = 3",
    "UPDATE app.companies SET verified_until = current_date",
    "UPDATE app.profiles SET is_staff = true",
    "INSERT INTO app.profiles (id, full_name, is_staff) VALUES (gen_random_uuid(), 'x', true)",
    "UPDATE app.store_stats SET deals_completed = 99",
    "INSERT INTO app.store_stats (company_id, window_end) VALUES (gen_random_uuid(), current_date)",
    "UPDATE app.reviews SET status = 'hidden'",
    "UPDATE app.reviews SET rating_overall = 5",
    "INSERT INTO app.deal_records (seller_company_id, buyer_country, buyer_label, product_title, value_band, "
    "delivery_result, outcome, completed_at) VALUES (gen_random_uuid(), 'AE', 'x', 'x', 'x', 'on_time', 'completed', now())",
    "UPDATE app.verification_events SET reason = 'x'",
    "DELETE FROM app.verification_events",
    "UPDATE app.product_history SET new_value = 'x'",
]


@pytest.mark.parametrize("statement", LOCKED_WRITES)
async def test_runtime_user_cannot_write_trusted_columns_or_tables(session: AsyncSession, statement: str) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await session.execute(text(statement))


async def test_level_changes_only_through_the_database_function(session: AsyncSession) -> None:
    company_id = (await session.execute(text(NEW_COMPANY), {"n": "Level Co"})).scalar_one()
    await session.execute(text("SELECT app.set_company_level(:c, 2, current_date + 365)"), {"c": company_id})
    row = (
        await session.execute(
            text("SELECT verification_level, status FROM app.companies WHERE id = :c"), {"c": company_id}
        )
    ).one()
    assert (row.verification_level, row.status) == (2, "verified")


async def test_public_view_hides_drafts_hidden_and_suspended_stores(session: AsyncSession) -> None:
    company_id = (await session.execute(text(NEW_COMPANY), {"n": "View Co"})).scalar_one()
    await session.execute(text("SELECT app.set_company_level(:c, 1, NULL)"), {"c": company_id})
    category = (
        await session.execute(text("INSERT INTO app.categories (slug, name) VALUES ('rice', 'Rice') RETURNING id"))
    ).scalar_one()
    await session.execute(
        text(
            "INSERT INTO app.store_profiles (company_id, slug, display_name, country, status) VALUES (:c, 'view-co', 'View Co', 'PK', 'published')"
        ),
        {"c": company_id},
    )
    for slug, status in (
        ("p-draft", "draft"),
        ("p-pub", "published"),
        ("p-hidden", "hidden"),
        ("p-removed", "removed"),
    ):
        await session.execute(
            text(
                "INSERT INTO app.products (company_id, category_id, slug, title, status) VALUES (:c, :k, :s, :t, :st)"
            ),
            {"c": company_id, "k": category, "s": slug, "t": f"Title {slug}", "st": status},
        )
    seen = {r[0] for r in await session.execute(text("SELECT slug FROM app.v_public_products"))}
    assert seen == {"p-pub"}
    await session.execute(text("UPDATE app.store_profiles SET status = 'suspended'"))
    assert (await session.execute(text("SELECT count(*) FROM app.v_public_products"))).scalar() == 0
    await session.execute(text("UPDATE app.store_profiles SET status = 'published'"))
    await session.execute(text("SELECT app.set_company_level(:c, 0, NULL)"), {"c": company_id})
    assert (await session.execute(text("SELECT count(*) FROM app.v_public_products"))).scalar() == 0


async def test_search_vector_is_built_with_accents_removed_and_follows_specs(session: AsyncSession) -> None:
    company_id = (await session.execute(text(NEW_COMPANY), {"n": "Vec Co"})).scalar_one()
    product_id = (
        await session.execute(
            text(
                "INSERT INTO app.products (company_id, slug, title, hs_code) VALUES (:c, 'a', 'Café Basmati 1121', '1006.30') RETURNING id"
            ),
            {"c": company_id},
        )
    ).scalar_one()
    match = "SELECT count(*) FROM app.products WHERE id = :p AND search_vector @@ websearch_to_tsquery('simple', :q)"
    assert (await session.execute(text(match), {"p": product_id, "q": "cafe"})).scalar() == 1
    assert (await session.execute(text(match), {"p": product_id, "q": "1006.30"})).scalar() == 1
    assert (await session.execute(text(match), {"p": product_id, "q": "moisture"})).scalar() == 0
    await session.execute(
        text("INSERT INTO app.product_specs (product_id, label, value) VALUES (:p, 'Moisture', '12 percent')"),
        {"p": product_id},
    )
    assert (await session.execute(text(match), {"p": product_id, "q": "moisture"})).scalar() == 1

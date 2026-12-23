"""Shared fixtures.

Database tests need Postgres (`docker compose up -d`). Locally they skip if it is unreachable; in CI they fail.
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import asyncpg
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.config import Settings
from saudaro_api.db.bootstrap import bootstrap
from saudaro_api.db.session import Database
from saudaro_api.main import create_app

if TYPE_CHECKING:
    from tests.apihelpers import Api

ADMIN_DSN = os.environ.get("TEST_ADMIN_DSN", "postgresql://postgres:postgres@127.0.0.1:54329/postgres")
TEST_DB = "saudaro_test"
HOST = ADMIN_DSN.split("@", 1)[1].split("/", 1)[0]
MIGRATOR_PASSWORD = "migrator-test-only"
APP_PASSWORD = "app-test-only"
APP_URL = f"postgresql+asyncpg://saudaro_app:{APP_PASSWORD}@{HOST}/{TEST_DB}"
MIGRATOR_URL = f"postgresql+asyncpg://saudaro_migrator:{MIGRATOR_PASSWORD}@{HOST}/{TEST_DB}"
ADMIN_TEST_DSN = ADMIN_DSN.rsplit("/", 1)[0] + f"/{TEST_DB}"
# 32 bytes, base64: a throwaway key used by tests only.
ENC_KEYS = "1:QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVowMTIzNDU="
ALL_TABLES = (
    "app.rfqs, app.rfq_counters, "
    "app.profiles, app.companies, app.company_members, app.invitations, app.notification_preferences, "
    "app.audit_log, app.rate_limits, app.fx_rates, app.categories, app.reports, app.saved_stores, "
    "app.saved_products, app.compare_sets, app.expiry_reminders, app.store_daily_stats, "
    "app.email_outbox, app.idempotency_keys, app.outbox, app.reminders_sent, app.notifications, "
    "app.number_counters, app.user_reauth, app.visit_seen, app.email_suppressions, "
    "app.user_consents, app.calc_prefills, app.landed_cost_estimates, app.tool_usage_daily, app.tool_seen, "
    "app.support_tickets, app.support_attachments, app.content_feedback, app.feedback_seen, app.help_search_misses, "
    "app.mfa_factors, app.mfa_recovery_codes, app.security_events, app.mfa_attempts, app.company_settings, "
    "app.auth_sessions"
)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "app_base_url": "https://app.example.test",
        "supabase_url": "https://project.example.test",
        "supabase_service_key": "service-key-test",
        "supabase_anon_key": "anon-key-test",
        "database_url": APP_URL,
        "field_enc_keys": ENC_KEYS,
        "breach_check_enabled": False,
        "mfa_enforcement": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


REPO_ROOT = Path(__file__).resolve().parent.parent


async def load_reference_content() -> None:
    """The reference tables (HS codes, Incoterms, help, ...) are filled once from the real files, like a deploy does."""
    from saudaro_api.content_sync import sync

    database = Database(APP_URL)
    try:
        await sync(database, REPO_ROOT)
    finally:
        await database.close()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def database_ready() -> bool:
    async def prepare() -> None:
        await bootstrap(ADMIN_DSN, TEST_DB, MIGRATOR_PASSWORD, APP_PASSWORD)
        conn = await asyncpg.connect(ADMIN_TEST_DSN)
        try:
            await conn.execute("DROP SCHEMA IF EXISTS app CASCADE")
            await conn.execute("DROP TABLE IF EXISTS public.alembic_version")
        finally:
            await conn.close()

    try:
        asyncio.run(prepare())
    except (OSError, asyncpg.PostgresError) as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Postgres is not reachable ({exc.__class__.__name__}); run `docker compose up -d`")
    env = {**os.environ, "MIGRATION_DATABASE_URL": MIGRATOR_URL}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env, capture_output=True)
    asyncio.run(load_reference_content())
    return True


@pytest_asyncio.fixture
async def admin() -> AsyncIterator[asyncpg.Connection]:
    """Superuser connection for assertions and cleanup; the API itself never gets this."""
    conn = await asyncpg.connect(ADMIN_TEST_DSN)
    try:
        yield conn
    finally:
        await conn.close()


@pytest_asyncio.fixture
async def db(database_ready: bool, admin: asyncpg.Connection) -> AsyncIterator[Database]:
    await admin.execute(f"TRUNCATE {ALL_TABLES} CASCADE")
    database = Database(APP_URL)
    yield database
    await database.close()


@pytest_asyncio.fixture
async def session(db: Database) -> AsyncIterator[AsyncSession]:
    async with db.sessionmaker() as s, s.begin():
        yield s


# ---- API tests with the real database and in-memory stand-ins for Supabase, email and the breach list ----
@pytest.fixture
def clean_db(database_ready: bool) -> None:
    async def wipe() -> None:
        conn = await asyncpg.connect(ADMIN_TEST_DSN)
        try:
            await conn.execute(f"TRUNCATE {ALL_TABLES} CASCADE")
        finally:
            await conn.close()

    asyncio.run(wipe())


@pytest.fixture
def api(clean_db: None) -> Iterator["Api"]:
    from tests.apihelpers import build_api

    with build_api() as built:
        yield built


@pytest.fixture
def admin_sync() -> None:
    return None


@pytest.fixture
def admin_conn_sync(clean_db: None):  # type: ignore[no-untyped-def]
    """Run one superuser query and get its rows back: for checking or changing what the API cannot."""

    def run(sql: str) -> list[asyncpg.Record]:
        async def go() -> list[asyncpg.Record]:
            conn = await asyncpg.connect(ADMIN_TEST_DSN)
            try:
                return list(await conn.fetch(sql))
            finally:
                await conn.close()

        rows: list[asyncpg.Record] = asyncio.run(go())
        return rows

    return run

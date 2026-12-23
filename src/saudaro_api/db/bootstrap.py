"""One-time database setup (roles and the database itself). Run by an administrator, not by the API.

Creates the migrator (owns the schema, runs migrations from CI) and the limited runtime user `saudaro_app`.
On Supabase the same statements are run once from the SQL editor.
"""

import asyncpg

_ROLES = ("saudaro_migrator", "saudaro_app")


async def bootstrap(admin_dsn: str, database: str, migrator_password: str, app_password: str) -> None:
    """`admin_dsn` is a superuser connection to any database on the server (for example `.../postgres`)."""
    conn = await asyncpg.connect(admin_dsn)
    try:
        for role, password in (("saudaro_migrator", migrator_password), ("saudaro_app", app_password)):
            exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
            verb = "ALTER" if exists else "CREATE"
            # Role names are fixed constants above; the password is passed as a quoted literal by the server.
            literal = await conn.fetchval("SELECT quote_literal($1::text)", password)
            await conn.execute(f"{verb} ROLE {role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {literal}")
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", database):
            await conn.execute(f'CREATE DATABASE "{database}"')
    finally:
        await conn.close()

    target = admin_dsn.rsplit("/", 1)[0] + f"/{database}"
    conn = await asyncpg.connect(target)
    try:
        await conn.execute(f'GRANT CREATE, CONNECT ON DATABASE "{database}" TO saudaro_migrator')
        await conn.execute(f'GRANT CONNECT ON DATABASE "{database}" TO saudaro_app')
        await conn.execute("GRANT CREATE, USAGE ON SCHEMA public TO saudaro_migrator")
    finally:
        await conn.close()


__all__ = ["bootstrap"]

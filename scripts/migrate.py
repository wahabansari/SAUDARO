"""One command to bring the database up to date: `uv run python scripts/migrate.py`.

It reads MIGRATION_DATABASE_URL from .env (or the environment), shows which migrations are waiting, applies them with
Alembic as the migrator user, then lists the tables in the app schema so the result can be checked at a glance.
Add `--dry-run` to see what is pending without changing anything.
"""

import asyncio
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


async def state(url: str) -> tuple[str | None, list[str]]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            exists = (await conn.execute(text("SELECT to_regclass('public.alembic_version')"))).scalar()
            current = (
                (await conn.execute(text("SELECT version_num FROM public.alembic_version"))).scalar()
                if exists
                else None
            )
            tables = (
                (
                    await conn.execute(
                        text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'app' ORDER BY 1")
                    )
                )
                .scalars()
                .all()
            )
        return current, list(tables)
    finally:
        await engine.dispose()


def main() -> int:
    load_env()
    url = os.environ.get("MIGRATION_DATABASE_URL")
    if not url:
        print("MIGRATION_DATABASE_URL is not set (put it in .env).")
        return 1
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    heads = ScriptDirectory.from_config(config).get_heads()
    current, _ = asyncio.run(state(url))
    host = url.split("@")[-1].split("/")[0]
    print(f"Database: {host}\nCurrent:  {current or 'nothing applied'}\nLatest:   {', '.join(heads)}")
    if current in heads:
        print("Already up to date.")
    elif "--dry-run" in sys.argv:
        print("Dry run: the migrations above would be applied.")
        return 0
    else:
        command.upgrade(config, "head")
    now, tables = asyncio.run(state(url))
    print(f"Now at:   {now}\nTables in app schema ({len(tables)}): {', '.join(tables)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

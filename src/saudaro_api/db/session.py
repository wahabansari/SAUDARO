from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


class Database:
    """Owns the engine. Created once at startup and closed at shutdown."""

    def __init__(self, url: str, *, echo: bool = False) -> None:
        # Supabase's pooler in transaction mode cannot reuse prepared statements, so the asyncpg cache is off.
        self.engine: AsyncEngine = create_async_engine(
            url, echo=echo, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args={"statement_cache_size": 0}
        )
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    async def close(self) -> None:
        await self.engine.dispose()


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One transaction per request: committed when the handler succeeds, rolled back on any error.

    A handler that must keep its writes while answering with an error (a failed login still counts and is audited)
    calls `await session.commit()` before it raises.
    """
    database: Database = request.app.state.services.db
    async with database.sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise

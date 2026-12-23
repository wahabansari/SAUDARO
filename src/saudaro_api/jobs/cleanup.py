"""Weekly job: remove files nothing points to, products removed long ago, and old rejected papers.

Run as `python -m saudaro_api.jobs.cleanup`. Each rule only deletes things that are already invisible to users.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.logging import configure_logging, get_logger
from saudaro_api.models_m2 import (
    Product,
    ProductDocument,
    ProductImage,
    StoreCertificate,
    StoreProfile,
    VerificationDocument,
)
from saudaro_api.storage import KYC_BUCKET, PRIVATE_BUCKET, PUBLIC_BUCKET, Storage, SupabaseStorage

log = get_logger(__name__)
ORPHAN_AFTER = timedelta(hours=24)  # a file is "an orphan" only after a full day, so an upload in progress is safe
REMOVED_PRODUCT_AFTER = timedelta(days=90)
OLD_PAPER_AFTER = timedelta(days=180)


async def _referenced(database: Database, bucket: str) -> set[str]:
    async with database.sessionmaker() as session:
        if bucket == PUBLIC_BUCKET:
            paths: set[str] = set()
            for base in (await session.execute(select(ProductImage.storage_path))).scalars():
                paths |= {f"{base}-{side}.webp" for side in (1200, 600, 240)}
            for column in (StoreProfile.logo_path, StoreProfile.cover_path):
                paths |= {p for p in (await session.execute(select(column))).scalars() if p}
            return paths
        if bucket == PRIVATE_BUCKET:
            docs = set((await session.execute(select(ProductDocument.file_path))).scalars())
            return docs | set((await session.execute(select(StoreCertificate.file_path))).scalars())
        return set((await session.execute(select(VerificationDocument.file_path))).scalars())


async def delete_orphans(database: Database, storage: Storage, now: datetime) -> int:
    removed = 0
    for bucket in (PUBLIC_BUCKET, PRIVATE_BUCKET, KYC_BUCKET):
        known = await _referenced(database, bucket)
        stale = [
            o.path
            for o in await storage.list_objects(bucket)
            if o.path not in known and o.created_at is not None and now - o.created_at > ORPHAN_AFTER
        ]
        await storage.delete(bucket, stale)
        removed += len(stale)
    return removed


async def purge_removed_products(database: Database, storage: Storage, now: datetime) -> int:
    cutoff = now - REMOVED_PRODUCT_AFTER
    async with database.sessionmaker() as session, session.begin():
        ids = list(
            (
                await session.execute(
                    select(Product.id).where(Product.status == "removed", Product.removed_at < cutoff)
                )
            ).scalars()
        )
        if not ids:
            return 0
        images = (
            (await session.execute(select(ProductImage.storage_path).where(ProductImage.product_id.in_(ids))))
            .scalars()
            .all()
        )
        docs = (
            (await session.execute(select(ProductDocument.file_path).where(ProductDocument.product_id.in_(ids))))
            .scalars()
            .all()
        )
        await session.execute(delete(Product).where(Product.id.in_(ids)))
    await storage.delete(PUBLIC_BUCKET, [f"{b}-{s}.webp" for b in images for s in (1200, 600, 240)])
    await storage.delete(PRIVATE_BUCKET, list(docs))
    return len(ids)


async def purge_old_papers(database: Database, storage: Storage, now: datetime) -> int:
    """Papers of applications that were decided more than 180 days ago, when the company did not keep the level."""
    cutoff = now - OLD_PAPER_AFTER
    async with database.sessionmaker() as session, session.begin():
        rows = (
            await session.execute(
                select(VerificationDocument.id, VerificationDocument.file_path).where(
                    VerificationDocument.status == "rejected", VerificationDocument.decided_at < cutoff
                )
            )
        ).all()
        if rows:
            await session.execute(delete(VerificationDocument).where(VerificationDocument.id.in_([r[0] for r in rows])))
    await storage.delete(KYC_BUCKET, [r[1] for r in rows])
    return len(rows)


async def run(database: Database, storage: Storage, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    return {
        "orphan_files": await delete_orphans(database, storage, now),
        "products_purged": await purge_removed_products(database, storage, now),
        "old_papers": await purge_old_papers(database, storage, now),
    }


def build_storage(settings: Settings) -> Storage:
    import httpx

    return SupabaseStorage(httpx.AsyncClient(), settings)


async def main() -> None:
    configure_logging()
    settings = get_settings()
    database = Database(settings.database_url.get_secret_value())
    try:
        log.info("cleanup_job_done", **await run(database, build_storage(settings)))
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())

"""Logo, signature and stamp: re-encoded on our side, so what is stored is always a clean PNG (section 8)."""

import contextlib
import io

from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import entitlements as ent
from saudaro_api import media
from saudaro_api.errors import AppError
from saudaro_api.models_m5 import BrandAsset
from saudaro_api.services import Services
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

MAX_BYTES = 1 * media.MB
MAX_SIDE = 4000
OUT_SIDE = 1200
KINDS = ("logo", "signature", "stamp")


def invalid(message: str = "Use a PNG or JPEG picture up to 1 MB and 4000 pixels wide.") -> AppError:
    return AppError("ASSET_INVALID", message, 422)


def reencode(data: bytes) -> tuple[bytes, int, int]:
    if media.detect_type(data, media.PHOTO_TYPES) not in media.PHOTO_TYPES:
        raise invalid()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ("PNG", "JPEG") or max(probe.size) > MAX_SIDE:
                raise invalid()
            probe.load()
            image = probe.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise invalid() from None
    image.thumbnail((OUT_SIDE, OUT_SIDE))
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue(), image.width, image.height


def path_of(company_id: str, kind: str) -> str:
    return f"brand/{company_id}/{kind}.png"


async def save(session: AsyncSession, svc: Services, company_id: str, kind: str, data: bytes) -> BrandAsset:
    await ent.require_feature(session, company_id, kind)
    if len(data) > MAX_BYTES:
        raise invalid()
    png, width, height = reencode(data)
    path = path_of(company_id, kind)
    try:
        await svc.storage.put(DEAL_BUCKET, path, png, "image/png")
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    row = (
        await session.execute(select(BrandAsset).where(BrandAsset.company_id == company_id, BrandAsset.kind == kind))
    ).scalar_one_or_none()
    if row is None:
        row = BrandAsset(company_id=company_id, kind=kind, storage_path=path, sha256="", width=0, height=0, bytes=0)
        session.add(row)
    row.sha256, row.width, row.height, row.bytes = media.sha256(png), width, height, len(png)
    await session.flush()
    return row


async def remove(session: AsyncSession, svc: Services, company_id: str, kind: str) -> None:
    row = (
        await session.execute(select(BrandAsset).where(BrandAsset.company_id == company_id, BrandAsset.kind == kind))
    ).scalar_one_or_none()
    if row is None:
        return
    await session.delete(row)
    await session.flush()
    with contextlib.suppress(StorageUnavailable):  # the orphan job removes it later
        await svc.storage.delete(DEAL_BUCKET, [row.storage_path])


async def list_assets(session: AsyncSession, company_id: str) -> list[dict[str, object]]:
    rows = (await session.execute(select(BrandAsset).where(BrandAsset.company_id == company_id))).scalars().all()
    return [
        {"kind": r.kind, "width": r.width, "height": r.height, "bytes": r.bytes, "updated_at": r.updated_at}
        for r in rows
    ]

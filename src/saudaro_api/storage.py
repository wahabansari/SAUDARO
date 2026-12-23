"""File storage behind one small interface. Production uses Supabase Storage over REST; tests use a memory fake."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

import httpx

from saudaro_api.config import Settings
from saudaro_api.logging import get_logger

log = get_logger(__name__)

PUBLIC_BUCKET = "public-media"
PRIVATE_BUCKET = "private-docs"
KYC_BUCKET = "kyc-docs"
DEAL_BUCKET = "deal-files"  # RFQ attachments, quotation PDFs, chat files (private)
SIGNED_LINK_SECONDS = 60


class StorageUnavailable(Exception):
    """The storage service could not be reached or refused the call."""


@dataclass(frozen=True)
class StoredObject:
    path: str
    created_at: datetime | None


class Storage(Protocol):
    async def put(self, bucket: str, path: str, data: bytes, content_type: str) -> None: ...
    async def get(self, bucket: str, path: str) -> bytes: ...
    async def delete(self, bucket: str, paths: list[str]) -> None: ...
    async def signed_url(self, bucket: str, path: str, expires_in: int = SIGNED_LINK_SECONDS) -> str: ...
    def public_url(self, path: str) -> str: ...
    async def list_objects(self, bucket: str) -> list[StoredObject]: ...


class SupabaseStorage:
    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._root = str(settings.supabase_url).rstrip("/") + "/storage/v1"
        key = settings.supabase_service_key.get_secret_value()
        # New-style keys (sb_secret_...) are not JWTs and go in `apikey` only.
        self._headers = {"apikey": key} if key.startswith("sb_") else {"apikey": key, "Authorization": f"Bearer {key}"}

    async def _call(
        self, method: str, path: str, *, headers: dict[str, str] | None = None, **kwargs: Any
    ) -> httpx.Response:
        try:
            return await self._client.request(
                method, f"{self._root}{path}", headers={**self._headers, **(headers or {})}, timeout=20.0, **kwargs
            )
        except httpx.HTTPError as exc:
            raise StorageUnavailable from exc

    async def put(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        response = await self._call(
            "POST",
            f"/object/{bucket}/{path}",
            content=data,
            headers={"content-type": content_type, "x-upsert": "false", "cache-control": "max-age=31536000"},
        )
        if response.status_code >= 300:
            log.error("storage_put_failed", status=response.status_code, bucket=bucket)
            raise StorageUnavailable

    async def get(self, bucket: str, path: str) -> bytes:
        response = await self._call("GET", f"/object/{bucket}/{path}")
        if response.status_code >= 300:
            raise StorageUnavailable
        return response.content

    async def delete(self, bucket: str, paths: list[str]) -> None:
        if not paths:
            return
        response = await self._call("DELETE", f"/object/{bucket}", json={"prefixes": paths})
        if response.status_code >= 300:
            log.error("storage_delete_failed", status=response.status_code, bucket=bucket)
            raise StorageUnavailable

    async def signed_url(self, bucket: str, path: str, expires_in: int = SIGNED_LINK_SECONDS) -> str:
        response = await self._call("POST", f"/object/sign/{bucket}/{path}", json={"expiresIn": expires_in})
        if response.status_code >= 300:
            raise StorageUnavailable
        return f"{self._root}{response.json()['signedURL']}"

    def public_url(self, path: str) -> str:
        return f"{self._root}/object/public/{PUBLIC_BUCKET}/{path}"

    async def list_objects(self, bucket: str) -> list[StoredObject]:
        found: list[StoredObject] = []
        folders = await self._list(bucket, "")
        for folder in folders:
            for item in await self._list(bucket, folder["name"]):
                created = item.get("created_at")
                found.append(
                    StoredObject(
                        f"{folder['name']}/{item['name']}",
                        datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
                    )
                )
        return found

    async def _list(self, bucket: str, prefix: str) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        offset = 0
        while True:
            response = await self._call(
                "POST", f"/object/list/{bucket}", json={"prefix": prefix, "limit": 100, "offset": offset}
            )
            if response.status_code >= 300:
                raise StorageUnavailable
            page: list[dict[str, str]] = response.json()
            out.extend(page)
            if len(page) < 100:
                return out
            offset += 100

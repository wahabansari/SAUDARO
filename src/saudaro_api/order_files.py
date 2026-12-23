"""Files for Module 4. A file is uploaded once (POST /v1/uploads) and is then named by a short-lived signed token
in the small JSON calls that use it. The token belongs to the user who uploaded the file."""

from dataclasses import dataclass
from typing import Any

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool
from itsdangerous import BadData, URLSafeTimedSerializer

from saudaro_api import media
from saudaro_api.errors import AppError
from saudaro_api.rfq_core import field_errors
from saudaro_api.services import Services
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable

TOKEN_HOURS = 24
PURPOSES = {
    "proof": (media.LIMIT_PROOF, False),
    "document": (media.LIMIT_ORDER_DOC, False),
    "evidence": (media.LIMIT_PROOF, False),
    "refund": (media.LIMIT_PROOF, False),
    "review_photo": (media.LIMIT_REVIEW_PHOTO, True),
}


@dataclass(frozen=True)
class Staged:
    key: str
    sha256: str
    size: int
    mime: str
    name: str | None


def _serializer(svc: Services) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(svc.settings.field_enc_keys.get_secret_value(), salt="saudaro-file-token")


async def stage(svc: Services, user_id: str, company_id: str, upload: UploadFile, purpose: str) -> tuple[str, Staged]:
    limit, photos_only = PURPOSES[purpose]
    data = await media.read_limited(upload, limit)
    mime = await run_in_threadpool(media.check_order_file, data, photos_only=photos_only)
    key = f"orders/staged/{media.new_object_path(company_id, mime)}"
    try:
        await svc.storage.put(DEAL_BUCKET, key, data, mime)
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    staged = Staged(key, media.sha256(data), len(data), mime, media.display_name(upload.filename))
    token = _serializer(svc).dumps(
        {"u": user_id, "p": purpose, "k": staged.key, "h": staged.sha256, "s": staged.size, "m": mime, "n": staged.name}
    )
    return str(token), staged


def read_token(svc: Services, token: str, user_id: str, purpose: str, field: str = "file_token") -> Staged:
    bad = field_errors([{"field": field, "message": "This file is not valid any more. Upload it again."}])
    try:
        data: Any = _serializer(svc).loads(token, max_age=TOKEN_HOURS * 3600)
    except BadData:
        raise bad from None
    if not isinstance(data, dict) or data.get("u") != user_id or data.get("p") != purpose:
        raise bad
    return Staged(str(data["k"]), str(data["h"]), int(data["s"]), str(data["m"]), data.get("n"))

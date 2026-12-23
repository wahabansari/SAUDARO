"""Signed keyset cursors: base64 text that holds the last sort key and id, valid for 30 minutes.

A cursor is tied to the query it came from (a hash of the filters), so it cannot be replayed on another query or edited.
"""

import hashlib
import json
from typing import Any

from itsdangerous import BadData, URLSafeTimedSerializer

from saudaro_api.errors import AppError

CURSOR_MAX_AGE = 1800


def _bad_cursor() -> AppError:
    return AppError(
        "VALIDATION_FAILED",
        "Some fields are invalid.",
        422,
        extra={"field_errors": [{"field": "cursor", "message": "This page link expired. Start the search again."}]},
    )


def query_hash(params: dict[str, Any]) -> str:
    blob = json.dumps(params, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


class CursorSigner:
    def __init__(self, secret: str) -> None:
        self._serializer = URLSafeTimedSerializer(secret, salt="saudaro-cursor")

    def make(self, payload: dict[str, Any], *, query: str) -> str:
        return str(self._serializer.dumps({**payload, "q": query}))

    def read(self, token: str, *, query: str) -> dict[str, Any]:
        try:
            data = self._serializer.loads(token, max_age=CURSOR_MAX_AGE)
        except BadData as exc:
            raise _bad_cursor() from exc
        if not isinstance(data, dict) or data.get("q") != query:
            raise _bad_cursor()
        return data

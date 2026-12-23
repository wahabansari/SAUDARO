"""Cache headers for the public reference routes (docs/backend-module6.md section 6): a weak ETag on the JSON body,
so a browser or CDN can ask "has it changed?" and get an empty 304. Calls that carry a person's data are never cached."""

import hashlib
import json
from typing import Any

from fastapi import Request, Response

NO_STORE = "no-store"


def cached_json(request: Request, payload: Any, max_age: int) -> Response:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode()
    etag = f'W/"{hashlib.sha256(body).hexdigest()[:24]}"'
    headers = {"Cache-Control": f"public, max-age={max_age}", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def private_json(payload: Any, status: int = 200) -> Response:
    body = json.dumps(payload, separators=(",", ":"), default=str).encode()
    return Response(body, status_code=status, media_type="application/json", headers={"Cache-Control": NO_STORE})

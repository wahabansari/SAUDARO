"""Pure ASGI middleware: request id, security headers and the body size cap."""

import json
import uuid
from collections.abc import MutableMapping
from typing import Any

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SECURITY_HEADERS = {
    b"strict-transport-security": b"max-age=31536000; includeSubDomains",
    b"x-content-type-options": b"nosniff",
    b"referrer-policy": b"no-referrer",
    b"content-security-policy": b"default-src 'none'; frame-ancestors 'none'",
}
_DOC_PATHS = ("/docs", "/redoc", "/openapi.json")
_UPLOAD_SUFFIXES = ("/images", "/documents", "/certificates", "/cover", "/logo")


class _TooLargeError(Exception):
    """Raised while reading the body once it passes the limit."""


class RequestContextMiddleware:
    """Gives every request an id (kept in logs and returned in X-Request-ID) and adds the security headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)
        is_doc = scope["path"].startswith(_DOC_PATHS)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers: MutableMapping[bytes, bytes] = {k.lower(): v for k, v in message.get("headers", [])}
                for name, value in _SECURITY_HEADERS.items():
                    if not (is_doc and name == b"content-security-policy"):
                        headers[name] = value
                headers[b"x-request-id"] = request_id.encode()
                headers.setdefault(b"cache-control", b"no-store")  # tokens and personal data are never cached
                message["headers"] = list(headers.items())
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            structlog.contextvars.clear_contextvars()


class BodyLimitMiddleware:
    """Cuts off request bodies above the limit with a 413 in the standard error shape.

    A declared Content-Length is checked up front. For streamed bodies the bytes are counted as they are read; once
    the limit is crossed, whatever the app answers (FastAPI turns a failed body read into a 400) is replaced by the 413.
    """

    def __init__(self, app: ASGIApp, max_bytes: int, upload_max_bytes: int | None = None) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.upload_max_bytes = upload_max_bytes or max_bytes

    def _limit(self, scope: Scope) -> int:
        """Only the upload URLs, and only with a multipart body, get the larger cap."""
        headers = dict(scope["headers"])
        is_multipart = headers.get(b"content-type", b"").lower().startswith(b"multipart/form-data")
        if scope["method"] == "POST" and is_multipart and scope["path"].endswith(_UPLOAD_SUFFIXES):
            return self.upload_max_bytes
        return self.max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit(scope)
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await self._reject(scope, send)
            return

        seen = 0
        exceeded = False
        replaced = False

        async def limited_receive() -> Message:
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    raise _TooLargeError
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal replaced
            if not exceeded:
                await send(message)
            elif not replaced and message["type"] == "http.response.start":
                replaced = True
                await self._reject(scope, send)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _TooLargeError:
            if not replaced:
                await self._reject(scope, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
        request_id: Any = scope.get("state", {}).get("request_id", "unknown")
        body = json.dumps(
            {"error": {"code": "PAYLOAD_TOO_LARGE", "message": "The request is too large.", "request_id": request_id}},
            separators=(",", ":"),
        ).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
        ]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})

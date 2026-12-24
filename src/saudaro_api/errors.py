"""One error shape for every failure: a code, a message and the request id. Never a stack trace."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from saudaro_api.logging import get_logger

log = get_logger(__name__)

_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "AUTH_SESSION_ENDED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    429: "AUTH_RATE_LIMITED",
}


class AppError(Exception):
    """A failure the caller may see. Subclass or instantiate with a stable `code`."""

    def __init__(self, code: str, message: str, status_code: int, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.extra = extra or {}


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def error_response(
    request: Request, status_code: int, code: str, message: str, extra: dict[str, Any] | None = None
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "request_id": request_id_of(request), **(extra or {})}}
    return JSONResponse(body, status_code=status_code, headers={"Cache-Control": "no-store"})


# Plain-language messages for form alerts. Pydantic's own text names regular expressions and types, so it is
# never sent. Fields that need a more specific hint are listed here; everything else gets a generic line.
_FIELD_HINTS = {
    "email": "Enter a valid email address, like name@company.com.",
    "phone": "Use digits, spaces and + only (7 to 20 characters).",
    "country": "Choose a valid country.",
    "website": "Enter a full address starting with http:// or https://.",
    "registration_no": "Enter 2 to 64 characters.",
    "tax_no": "Enter 2 to 64 characters.",
    "token": "This link is not valid.",  # nosec B105 - user-facing message, not a secret
    "token_hash": "This link is not valid.",  # nosec B105 - user-facing message, not a secret
    "language": "Use a language code like en or en-GB.",
}


def _friendly(field: str, kind: str, ctx: dict[str, Any], default: str) -> str:
    if kind == "missing":
        return "This field is required."
    if kind == "extra_forbidden":
        return "This field is not allowed."
    if kind in {"string_too_short", "too_short"}:
        low = ctx.get("min_length", 1)
        return "This field cannot be empty." if low == 1 else f"Use at least {low} characters."
    if kind in {"string_too_long", "too_long"}:
        return f"Use {ctx.get('max_length', 'fewer')} characters or fewer."
    if kind in {"literal_error", "enum"}:
        return "Choose one of the allowed values."
    if kind in {"string_type", "int_type", "bool_type", "dict_type", "list_type", "model_attributes_type"}:
        return "This value has the wrong type."
    if kind in {"json_invalid", "model_type"}:
        return "The request body must be valid JSON."
    if field in _FIELD_HINTS:
        return _FIELD_HINTS[field]
    if kind == "value_error":
        # Our own validators raise readable sentences ("You must accept the terms.").
        return default.removeprefix("Value error, ")
    return "This value is not in the right format."


def _field_errors(exc: RequestValidationError) -> list[dict[str, str]]:
    # Only the location and a short message: the offending input value is never echoed back.
    out: list[dict[str, str]] = []
    for e in exc.errors():
        parts = [str(p) for p in e["loc"] if p not in ("body", "query")]
        field = "" if e["type"] in {"json_invalid", "model_attributes_type", "model_type"} else ".".join(parts)
        message = _friendly(field.split(".")[-1], e["type"], e.get("ctx") or {}, str(e["msg"]))
        out.append({"field": field, "message": message})
    return out


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(request, exc.status_code, exc.code, exc.message, exc.extra)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(
            request, 422, "VALIDATION_FAILED", "Some fields are invalid.", {"field_errors": _field_errors(exc)}
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _STATUS_CODES.get(exc.status_code, "REQUEST_FAILED")
        return error_response(request, exc.status_code, code, "The request could not be completed.")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled_error", exc_info=exc, path=request.url.path)
        return error_response(request, 500, "INTERNAL_ERROR", "Something went wrong on our side.")

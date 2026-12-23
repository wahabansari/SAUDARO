import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from saudaro_api.config import Settings
from saudaro_api.errors import AppError
from saudaro_api.logging import redact
from saudaro_api.main import create_app


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=5)


def _app(settings: Settings) -> FastAPI:
    app = create_app(settings)

    @app.post("/v1/_echo")
    async def echo(body: _Body) -> dict[str, str]:
        return {"name": body.name}

    @app.get("/v1/_boom")
    async def boom() -> None:
        raise RuntimeError("secret table app.companies exploded")

    @app.get("/v1/_conflict")
    async def conflict() -> None:
        raise AppError("CONFLICT", "The last owner cannot be removed.", 409)

    return app


def test_validation_error_names_fields_and_never_echoes_input(settings: Settings) -> None:
    client = TestClient(_app(settings))
    response = client.post("/v1/_echo", json={"name": "far-too-long-value", "extra": 1})
    error = response.json()["error"]
    assert response.status_code == 422
    assert error["code"] == "VALIDATION_FAILED"
    assert {item["field"] for item in error["field_errors"]} == {"name", "extra"}
    assert "far-too-long-value" not in response.text


def test_unhandled_error_hides_internals(settings: Settings) -> None:
    client = TestClient(_app(settings), raise_server_exceptions=False)
    response = client.get("/v1/_boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "app.companies" not in response.text
    assert "Traceback" not in response.text


def test_app_error_uses_its_code_and_status(settings: Settings) -> None:
    response = TestClient(_app(settings)).get("/v1/_conflict")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_log_redaction_hides_secret_fields() -> None:
    event = redact(
        None,
        "info",
        {
            "event": "login",
            "password": "hunter2",
            "Authorization": "Bearer abc",
            "tax_number": "123",
            "email_domain": "x",
        },
    )
    assert json.dumps(event).count("[redacted]") == 3
    assert event["email_domain"] == "x"


def test_streamed_body_over_the_limit_is_cut_off_without_content_length(settings: Settings) -> None:
    client = TestClient(_app(settings), raise_server_exceptions=False)

    def chunks() -> object:
        for _ in range(12):
            yield b"x" * 100_000

    response = client.post("/v1/_echo", content=chunks(), headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_malformed_json_is_a_validation_error_not_a_crash(settings: Settings) -> None:
    client = TestClient(_app(settings))
    response = client.post("/v1/_echo", content=b"{not json", headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_wrong_content_type_is_rejected(settings: Settings) -> None:
    client = TestClient(_app(settings))
    response = client.post("/v1/_echo", content=b'{"name":"ab"}', headers={"content-type": "text/plain"})
    assert response.status_code == 422


def test_missing_body_lists_the_field(settings: Settings) -> None:
    client = TestClient(_app(settings))
    response = client.post("/v1/_echo")
    assert response.status_code == 422
    assert response.json()["error"]["field_errors"]

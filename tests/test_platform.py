from fastapi.testclient import TestClient

from saudaro_api.main import create_app
from tests.apihelpers import Api
from tests.conftest import make_settings


def test_health_is_public_and_carries_a_request_id(client: TestClient) -> None:
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_security_headers_are_on_every_response(client: TestClient) -> None:
    headers = client.get("/v1/health").headers
    assert headers["strict-transport-security"].startswith("max-age=31536000")
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]


def test_unknown_url_uses_the_error_envelope_without_internals(client: TestClient) -> None:
    response = client.get("/v1/nope")
    error = response.json()["error"]
    assert response.status_code == 404
    assert set(error) == {"code", "message", "request_id"}
    assert response.headers["cache-control"] == "no-store"


def test_oversized_body_is_refused(client: TestClient) -> None:
    response = client.post("/v1/health", content=b"x" * 262_145)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_docs_are_off_in_production() -> None:
    prod = make_settings(environment="production", email_provider="mailtrap", email_api_key="k")
    client = TestClient(create_app(prod))
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_cors_allows_only_the_web_app_origin(client: TestClient) -> None:
    ok = client.options(
        "/v1/health", headers={"origin": "https://app.example.test", "access-control-request-method": "GET"}
    )
    bad = client.options(
        "/v1/health", headers={"origin": "https://evil.example.test", "access-control-request-method": "GET"}
    )
    assert ok.headers.get("access-control-allow-origin") == "https://app.example.test"
    assert "access-control-allow-origin" not in bad.headers


def test_head_health_is_allowed_for_monitors(client: TestClient) -> None:
    response = client.head("/v1/health")
    assert response.status_code == 200
    assert response.headers["x-request-id"]


def test_trailing_slash_is_not_redirected(client: TestClient) -> None:
    response = client.get("/v1/health/", follow_redirects=False)
    assert response.status_code == 404


def test_wrong_method_uses_the_envelope(client: TestClient) -> None:
    response = client.post("/v1/health", json={})
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_every_request_gets_a_different_id(client: TestClient) -> None:
    ids = {client.get("/v1/health").headers["x-request-id"] for _ in range(20)}
    assert len(ids) == 20


def test_oversize_answer_is_not_cacheable(client: TestClient) -> None:
    response = client.post("/v1/health", content=b"x" * 262_145)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_validation_messages_are_plain_and_never_show_patterns_or_input(api: Api) -> None:
    secret = "my-secret-value-99"
    cases = [
        ("/v1/auth/signup", api.signup_body("nope")),
        ("/v1/auth/signup", api.signup_body("a@example.com", password="short", phone="abc", country="pk")),
        ("/v1/auth/signup", api.signup_body("a@example.com", accepted_terms=False)),
        ("/v1/auth/login", {"email": secret, "password": ""}),
        ("/v1/auth/signup", {"nothing": secret}),
    ]
    for url, body in cases:
        response = api.client.post(url, json=body)
        assert response.status_code == 422
        text = response.text
        assert secret not in text
        for message in (e["message"] for e in response.json()["error"]["field_errors"]):
            assert "^" not in message and "pattern" not in message.lower() and "Value error" not in message
            assert "String should" not in message and "value is not a valid" not in message
    errors = {
        e["field"]: e["message"]
        for e in api.client.post("/v1/auth/signup", json=cases[1][1]).json()["error"]["field_errors"]
    }
    assert errors["password"] == "Use at least 12 characters."
    assert errors["phone"] == "Use digits, spaces and + only (7 to 20 characters)."
    assert errors["country"] == "Choose a valid country."
    missing = api.client.post("/v1/auth/signup", json={}).json()["error"]["field_errors"]
    assert {e["message"] for e in missing} == {"This field is required."}
    broken = api.client.post("/v1/auth/login", content=b"{bad", headers={"content-type": "application/json"})
    assert broken.json()["error"]["field_errors"] == [{"field": "", "message": "The request body must be valid JSON."}]

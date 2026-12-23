import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from saudaro_api.auth.jwt import TokenUser, TokenVerifier, current_user
from saudaro_api.config import Settings
from saudaro_api.main import create_app

KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


class _SigningKey:
    def __init__(self, key: Any) -> None:
        self.key = key.public_key()


class _FakeJwks:
    def get_signing_key_from_jwt(self, _token: str) -> _SigningKey:
        return _SigningKey(KEY)


def _token(settings: Settings, *, key: Any = KEY, exp_in: int = 900, **overrides: Any) -> str:
    claims = {
        "sub": "user-1",
        "email": "a@example.test",
        "aud": "authenticated",
        "iss": settings.jwt_issuer,
        "exp": int(time.time()) + exp_in,
        **overrides,
    }
    return jwt.encode(claims, key, algorithm="ES256")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app: FastAPI = create_app(settings, TokenVerifier(settings, _FakeJwks()))  # type: ignore[arg-type]

    @app.get("/v1/_whoami")
    async def whoami(user: TokenUser = Depends(current_user)) -> dict[str, str]:
        return {"id": user.id}

    return TestClient(app, raise_server_exceptions=False)


def test_valid_token_is_accepted(client: TestClient, settings: Settings) -> None:
    response = client.get("/v1/_whoami", headers={"authorization": f"Bearer {_token(settings)}"})
    assert response.status_code == 200
    assert response.json() == {"id": "user-1"}


def test_missing_token_is_401(client: TestClient) -> None:
    assert client.get("/v1/_whoami").status_code == 401


def test_expired_token_asks_for_a_refresh(client: TestClient, settings: Settings) -> None:
    response = client.get("/v1/_whoami", headers={"authorization": f"Bearer {_token(settings, exp_in=-60)}"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_EXPIRED"


@pytest.mark.parametrize("overrides", [{"aud": "other"}, {"iss": "https://evil.example.test/auth/v1"}])
def test_wrong_audience_or_issuer_is_rejected(
    client: TestClient, settings: Settings, overrides: dict[str, Any]
) -> None:
    response = client.get("/v1/_whoami", headers={"authorization": f"Bearer {_token(settings, **overrides)}"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_SESSION_ENDED"


def test_token_signed_by_another_key_is_rejected(client: TestClient, settings: Settings) -> None:
    response = client.get("/v1/_whoami", headers={"authorization": f"Bearer {_token(settings, key=OTHER_KEY)}"})
    assert response.status_code == 401

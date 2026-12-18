"""Tests for X-Session-Token validation and CORS middleware behavior."""

from uuid import uuid1, uuid4

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.session import SESSION_HEADER_NAME, require_session_token
from app.main import create_app


def _build_session_test_app() -> FastAPI:
    """Create an isolated FastAPI app to test the session dependency."""
    test_app = FastAPI()

    @test_app.get("/protected")
    def protected_route(token: str = Depends(require_session_token)) -> dict[str, str]:
        return {"session_token": token}

    return test_app


def test_valid_uuid_v4_token_is_normalized() -> None:
    client = TestClient(_build_session_test_app())
    raw_token = str(uuid4()).upper()

    response = client.get("/protected", headers={SESSION_HEADER_NAME: f"  {raw_token}  "})

    assert response.status_code == 200
    assert response.json() == {"session_token": raw_token.lower()}


def test_missing_session_token_rejected() -> None:
    client = TestClient(_build_session_test_app())

    response = client.get("/protected")

    assert response.status_code == 401
    assert response.json() == {
        "detail": {
            "error_code": "INVALID_SESSION_TOKEN",
            "message": "Missing X-Session-Token header.",
        }
    }


def test_malformed_session_token_rejected() -> None:
    client = TestClient(_build_session_test_app())

    response = client.get("/protected", headers={SESSION_HEADER_NAME: "not-a-valid-uuid"})

    assert response.status_code == 401
    assert response.json()["detail"]["error_code"] == "INVALID_SESSION_TOKEN"


def test_non_v4_uuid_rejected() -> None:
    client = TestClient(_build_session_test_app())
    v1_token = str(uuid1())

    response = client.get("/protected", headers={SESSION_HEADER_NAME: v1_token})

    assert response.status_code == 401
    assert response.json() == {
        "detail": {
            "error_code": "INVALID_SESSION_TOKEN",
            "message": "Invalid X-Session-Token version. Expected a UUID v4.",
        }
    }


def test_cors_allows_configured_origin_and_session_header() -> None:
    app = create_app(Settings(_env_file=None, allowed_origins="http://localhost:5173"))
    client = TestClient(app)

    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": SESSION_HEADER_NAME,
        },
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    allow_headers = response.headers.get("access-control-allow-headers", "").lower()
    assert "x-session-token" in allow_headers


def test_cors_rejects_disallowed_origin() -> None:
    app = create_app(Settings(_env_file=None, allowed_origins="http://localhost:5173"))
    client = TestClient(app)

    response = client.get("/health", headers={"Origin": "https://evil.example.com"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers

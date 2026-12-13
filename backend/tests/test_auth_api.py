import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.auth_service import auth_token_rate_limiter, verify_session_token

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    auth_token_rate_limiter.reset()
    yield
    auth_token_rate_limiter.reset()


@pytest.mark.parametrize("endpoint", ["/api/v1/auth/session", "/api/v1/auth/token"])
@pytest.mark.parametrize("customer_id", ["c_demo_001", "c_demo_002"])
def test_auth_valid_demo_persona_returns_200(endpoint: str, customer_id: str):
    res = client.post(endpoint, json={"customer_id": customer_id})
    assert res.status_code == 200
    body = res.json()
    assert body["customer_id"] == customer_id
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0

    claims = verify_session_token(body["access_token"])
    assert claims["customer_id"] == customer_id


@pytest.mark.parametrize("endpoint", ["/api/v1/auth/session", "/api/v1/auth/token"])
def test_auth_unknown_customer_returns_401(endpoint: str):
    res = client.post(endpoint, json={"customer_id": "c_unknown_999"})
    assert res.status_code == 401
    assert "unknown" in res.json()["detail"].lower()


def test_auth_token_endpoint_rate_limited_per_ip(monkeypatch):
    monkeypatch.setattr(auth_token_rate_limiter, "max_requests", 3)
    monkeypatch.setattr(auth_token_rate_limiter, "window_seconds", 60)

    for _ in range(3):
        res = client.post("/api/v1/auth/session", json={"customer_id": "c_demo_001"})
        assert res.status_code == 200

    blocked = client.post("/api/v1/auth/token", json={"customer_id": "c_demo_001"})
    assert blocked.status_code == 429
    assert "retry-after" in {k.lower() for k in blocked.headers}

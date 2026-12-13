import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.config import _LEGACY_DEFAULT_SESSION_SECRET, Settings, get_settings
from app.main import app


def test_production_missing_session_secret_refuses_to_start(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    with pytest.raises(ValueError, match="SESSION_SECRET must be configured"):
        Settings(_env_file=None)


def test_production_short_session_secret_refuses_to_start(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", "too-short-secret")

    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(_env_file=None)


def test_legacy_default_session_secret_rejected(monkeypatch):
    for env in ("development", "test", "production"):
        monkeypatch.setenv("ENVIRONMENT", env)
        monkeypatch.setenv("APP_ENV", env)
        monkeypatch.setenv("SESSION_SECRET", _LEGACY_DEFAULT_SESSION_SECRET)

        with pytest.raises(ValueError, match="legacy default secret"):
            Settings(_env_file=None)


def test_dev_and_test_unset_session_secret_generates_ephemeral_secret_and_warns(monkeypatch, caplog):
    for env in ("development", "test"):
        monkeypatch.setenv("ENVIRONMENT", env)
        monkeypatch.setenv("APP_ENV", env)
        monkeypatch.delenv("SESSION_SECRET", raising=False)

        with caplog.at_level("WARNING", logger="agentpay"):
            settings = Settings(_env_file=None)

        assert settings.session_secret
        assert len(settings.session_secret) >= 32
        assert settings.session_secret != _LEGACY_DEFAULT_SESSION_SECRET
        assert "will not survive a restart" in caplog.text


def test_webhook_endpoint_rejects_when_secret_unconfigured(monkeypatch):
    client = TestClient(app)
    payload = json.dumps({"event": "payment.captured"}, separators=(",", ":"))
    sig = hmac.new(b"mock_webhook_secret", payload.encode("utf-8"), hashlib.sha256).hexdigest()

    settings = get_settings()
    monkeypatch.setattr(settings, "webhook_secret", None)

    res = client.post(
        "/api/v1/webhooks/razorpay",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": sig,
        },
    )
    assert res.status_code == 400
    assert "signature" in res.json()["detail"].lower()


def test_webhook_endpoint_accepts_validly_signed_webhook(monkeypatch):
    client = TestClient(app)
    secret = "test_valid_webhook_secret_123456"
    payload = json.dumps(
        {
            "event": "payment.captured",
            "event_id": "evt_stage1_valid_sig_001",
            "payload": {"payment": {"entity": {"id": "pay_test_001"}}},
        },
        separators=(",", ":"),
    )
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()

    settings = get_settings()
    monkeypatch.setattr(settings, "webhook_secret", secret)

    res = client.post(
        "/api/v1/webhooks/razorpay",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": sig,
        },
    )
    assert res.status_code == 200
    assert res.json()["status"] in {"processed", "already_processed"}

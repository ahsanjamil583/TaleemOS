from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


def _make_settings(**overrides: str) -> Settings:
    defaults = {
        "app_name": "TaleemOS",
        "app_env": "test",
        "app_secret_key": "test-secret-key-at-least-16-chars",
        "database_url": "postgresql+psycopg://taleemos:pw@localhost:5432/taleemos",
        "cors_origins": "http://localhost:5173",
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


def test_missing_secret_fails_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_trivial_secret_fails_safely() -> None:
    with pytest.raises(ValidationError):
        _make_settings(app_secret_key="changeme")


def test_non_postgres_url_fails_safely() -> None:
    with pytest.raises(ValidationError):
        _make_settings(database_url="sqlite:///./local.db")


def test_liveness_returns_ok() -> None:
    app = create_app(_make_settings())
    with TestClient(app) as client:
        response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "taleemos-api"
    assert body["environment"] == "test"


def test_readiness_returns_200_when_database_is_reachable() -> None:
    app = create_app(_make_settings())
    with patch(
        "app.modules.health.router.check_database_health",
        new=AsyncMock(return_value=(True, None)),
    ):
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert body["detail"] is None


def test_readiness_returns_503_when_database_is_unavailable() -> None:
    app = create_app(_make_settings())
    with patch(
        "app.modules.health.router.check_database_health",
        new=AsyncMock(return_value=(False, "Database connection unavailable")),
    ):
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["database"] == "unavailable"
    assert body["detail"] == "Database connection unavailable"

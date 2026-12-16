"""Tests for the health endpoints (NFR-REL-01).

The real checks need PostgreSQL and Redis. Here we replace them with fake functions
(monkeypatch), so we can test every case without any service running.
"""

import pytest
from fastapi.testclient import TestClient

from app.services import health as health_service


async def _ok() -> bool:
    return True


async def _fail() -> bool:
    return False


def test_live_returns_ok(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_database_and_redis_are_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "check_database", _ok)
    monkeypatch.setattr(health_service, "check_redis", _ok)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_ready_when_database_is_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_service, "check_database", _fail)
    monkeypatch.setattr(health_service, "check_redis", _ok)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "checks": {"database": "error", "redis": "ok"},
    }


def test_ready_when_redis_is_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_service, "check_database", _ok)
    monkeypatch.setattr(health_service, "check_redis", _fail)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}

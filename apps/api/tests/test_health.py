"""Tests for the health endpoints (NFR-REL-01).

The first ready test uses the real PostgreSQL and Redis. To test the "down" cases,
the others replace the checks with fake functions (monkeypatch).
"""

import pytest
from httpx import AsyncClient

from app.services import health as health_service

pytestmark = pytest.mark.anyio


async def _ok() -> bool:
    return True


async def _fail() -> bool:
    return False


async def test_live_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_with_the_real_database_and_redis(client: AsyncClient) -> None:
    # No fakes: the checks really talk to the test PostgreSQL and Redis.
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


async def test_ready_when_database_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "check_database", _fail)
    monkeypatch.setattr(health_service, "check_redis", _ok)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "checks": {"database": "error", "redis": "ok"},
    }


async def test_ready_when_redis_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "check_database", _ok)
    monkeypatch.setattr(health_service, "check_redis", _fail)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}

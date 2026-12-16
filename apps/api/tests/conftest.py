"""Shared test setup. pytest loads this file automatically before the tests."""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

# Tests must not depend on anyone's .env file. Real environment variables win over
# .env, so we set test values here, before the app is imported.
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"

from app.main import app  # noqa: E402  (must come after the environment is set)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A test client that calls the app directly, without a real server."""
    with TestClient(app) as test_client:
        yield test_client

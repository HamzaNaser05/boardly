"""Tests for log-in and GET /users/me (FR-AUTH-03, NFR-SEC-02, NFR-OBS-01)."""

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import JsonFormatter
from app.core.security import DUMMY_PASSWORD_HASH, hash_password
from app.core.tokens import ACCESS_TOKEN_LIFETIME, create_access_token
from app.models.user import User
from app.repositories.users import create_user
from app.services import auth as auth_service

pytestmark = pytest.mark.anyio

LOGIN_URL = "/api/v1/auth/login"
ME_URL = "/api/v1/users/me"
EMAIL = "hamza@example.com"
PASSWORD = "a-good-long-password"


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    """A saved user whose password is PASSWORD."""
    return await create_user(
        db_session,
        email=EMAIL,
        password_hash=await hash_password(PASSWORD),
        display_name="Hamza",
    )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def without_request_id(body: dict[str, Any]) -> dict[str, Any]:
    """The error body minus request_id, which is different for every request."""
    error = dict(body["error"])
    del error["request_id"]
    return error


# --- Log-in ------------------------------------------------------------------


async def test_log_in_returns_a_token_that_works(client: AsyncClient, user: User) -> None:
    response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == ACCESS_TOKEN_LIFETIME.total_seconds()

    me = await client.get(ME_URL, headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == str(user.id)


async def test_the_email_ignores_upper_and_lower_case(client: AsyncClient, user: User) -> None:
    response = await client.post(
        LOGIN_URL, json={"email": "HAMZA@Example.com", "password": PASSWORD}
    )

    assert response.status_code == 200


async def test_wrong_password_and_unknown_email_get_the_same_answer(
    client: AsyncClient, user: User
) -> None:
    wrong_password = await client.post(LOGIN_URL, json={"email": EMAIL, "password": "wrong-one"})
    unknown_email = await client.post(
        LOGIN_URL, json={"email": "nobody@example.com", "password": PASSWORD}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert without_request_id(wrong_password.json()) == without_request_id(unknown_email.json())
    assert wrong_password.json()["error"]["code"] == "invalid_credentials"
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


async def test_an_unknown_email_still_checks_a_password(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # This is what makes both cases take the same time.
    checked_hashes: list[str] = []

    async def spy(password_hash: str, password: str) -> bool:
        checked_hashes.append(password_hash)
        return False

    monkeypatch.setattr(auth_service, "verify_password", spy)

    await client.post(LOGIN_URL, json={"email": "nobody@example.com", "password": PASSWORD})

    assert checked_hashes == [DUMMY_PASSWORD_HASH]


async def test_a_deactivated_account_cannot_log_in(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    user.is_active = False
    await db_session.flush()

    response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


async def test_the_password_and_token_never_appear_in_the_logs(
    client: AsyncClient, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD})
        token = response.json()["access_token"]
        await client.get(ME_URL, headers=bearer(token))

    assert PASSWORD not in caplog.text
    assert token not in caplog.text


# --- GET /users/me -------------------------------------------------------------


async def test_me_returns_the_user_without_the_hash(client: AsyncClient, user: User) -> None:
    response = await client.get(ME_URL, headers=bearer(create_access_token(user.id)))

    assert response.status_code == 200
    assert response.json() == {
        "id": str(user.id),
        "email": EMAIL,
        "display_name": "Hamza",
        "is_verified": False,
        "created_at": user.created_at.isoformat().replace("+00:00", "Z"),
        # This user was made without a group. See test_current_user.py.
        "permissions": [],
    }


async def test_me_without_a_token_is_401(client: AsyncClient) -> None:
    response = await client.get(ME_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_me_with_a_bad_token_is_401(client: AsyncClient) -> None:
    response = await client.get(ME_URL, headers=bearer("not-a-token"))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_me_with_an_expired_token_is_401(client: AsyncClient, user: User) -> None:
    issued_long_ago = datetime(2000, 1, 1, tzinfo=UTC)
    token = create_access_token(user.id, now=issued_long_ago)

    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401


async def test_me_for_a_user_that_no_longer_exists_is_401(client: AsyncClient) -> None:
    token = create_access_token(uuid.uuid4())

    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401


async def test_me_for_a_deactivated_account_is_403(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    token = create_access_token(user.id)
    user.is_active = False
    await db_session.flush()

    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


async def test_the_request_log_line_has_the_user_id(
    client: AsyncClient, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        await client.get(ME_URL, headers=bearer(create_access_token(user.id)))

    records = [r for r in caplog.records if r.name == "app.request"]
    line = json.loads(JsonFormatter().format(records[0]))
    assert line["user_id"] == str(user.id)

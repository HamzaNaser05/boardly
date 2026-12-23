"""Tests for refresh tokens, refresh and log-out (FR-AUTH-03, FR-AUTH-04, FR-AUTH-05,
NFR-SEC-02, NFR-SEC-03)."""

import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import anyio
import pytest
from httpx import AsyncClient, Response
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.core.errors import UnauthorizedError
from app.core.logging_config import JsonFormatter
from app.core.redis import get_redis
from app.core.security import hash_password
from app.core.tokens import REFRESH_TOKEN_LIFETIME, hash_refresh_token
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.refresh_tokens import get_refresh_token_for_update
from app.repositories.users import create_user
from app.routers.auth import REFRESH_COOKIE_NAME
from app.schemas.auth import LoginRequest
from app.services import auth as auth_service

pytestmark = pytest.mark.anyio

LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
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


def with_cookie(refresh_token: str) -> dict[str, str]:
    """Headers that send this refresh token as the cookie.

    We send the cookie by hand, so each test chooses exactly which token it sends.
    (The test client does not send Secure cookies back by itself, because its
    address is http://test, not https.)
    """
    return {"Cookie": f"{REFRESH_COOKIE_NAME}={refresh_token}"}


def refresh_cookie(response: Response) -> str:
    """The refresh token the response put in the cookie."""
    token = response.cookies.get(REFRESH_COOKIE_NAME)
    assert token is not None, "the response set no refresh token cookie"
    return token


async def log_in(client: AsyncClient) -> str:
    """Log in and return the refresh token from the cookie."""
    response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200
    return refresh_cookie(response)


async def row_for(session: AsyncSession, token: str) -> RefreshToken:
    """The database row of a token, read fresh from the database."""
    row = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(token))
        .execution_options(populate_existing=True)
    )
    assert row is not None
    return row


# --- Log-in sets the cookie -----------------------------------------------------


async def test_log_in_sets_a_safe_refresh_cookie(client: AsyncClient, user: User) -> None:
    response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD})

    set_cookie = response.headers["set-cookie"]
    flags = [part.strip().lower() for part in set_cookie.split(";")]
    assert set_cookie.startswith(f"{REFRESH_COOKIE_NAME}=")
    assert "httponly" in flags
    assert "secure" in flags
    assert "samesite=lax" in flags
    assert "path=/api/v1/auth" in flags
    assert f"max-age={int(REFRESH_TOKEN_LIFETIME.total_seconds())}" in flags


async def test_only_the_hash_of_the_token_is_stored(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    token = await log_in(client)

    rows = (await db_session.scalars(select(RefreshToken))).all()
    assert len(rows) == 1
    assert rows[0].token_hash == hash_refresh_token(token)
    assert rows[0].token_hash != token
    assert rows[0].user_id == user.id
    assert rows[0].revoked_at is None


async def test_the_refresh_token_lasts_7_days(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    before = datetime.now(UTC)
    token = await log_in(client)
    after = datetime.now(UTC)

    expires_at = (await row_for(db_session, token)).expires_at
    assert before + REFRESH_TOKEN_LIFETIME <= expires_at <= after + REFRESH_TOKEN_LIFETIME


async def test_a_failed_log_in_sets_no_cookie(client: AsyncClient, user: User) -> None:
    response = await client.post(LOGIN_URL, json={"email": EMAIL, "password": "wrong-one"})

    assert response.status_code == 401
    assert "set-cookie" not in response.headers


# --- Refresh ----------------------------------------------------------------------


async def test_refresh_gives_a_working_access_token_and_a_new_cookie(
    client: AsyncClient, user: User
) -> None:
    old_token = await log_in(client)

    response = await client.post(REFRESH_URL, headers=with_cookie(old_token))

    assert response.status_code == 200
    new_token = refresh_cookie(response)
    assert new_token != old_token
    access_token = response.json()["access_token"]
    me = await client.get(ME_URL, headers={"Authorization": f"Bearer {access_token}"})
    assert me.json()["id"] == str(user.id)


async def test_refresh_revokes_the_old_token_and_links_it_to_the_new_one(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    old_token = await log_in(client)

    response = await client.post(REFRESH_URL, headers=with_cookie(old_token))

    old_row = await row_for(db_session, old_token)
    new_row = await row_for(db_session, refresh_cookie(response))
    assert old_row.revoked_at is not None
    assert old_row.replaced_by == new_row.id
    assert new_row.revoked_at is None


async def test_the_new_token_works_for_the_next_refresh(client: AsyncClient, user: User) -> None:
    first = await log_in(client)
    second = refresh_cookie(await client.post(REFRESH_URL, headers=with_cookie(first)))

    response = await client.post(REFRESH_URL, headers=with_cookie(second))

    assert response.status_code == 200


async def test_refresh_without_a_cookie_is_401(client: AsyncClient) -> None:
    response = await client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_refresh_with_an_unknown_token_is_401(client: AsyncClient) -> None:
    response = await client.post(REFRESH_URL, headers=with_cookie("made-up-token"))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_refresh_with_an_expired_token_is_401(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    token = await log_in(client)
    row = await row_for(db_session, token)
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.flush()

    response = await client.post(REFRESH_URL, headers=with_cookie(token))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_refresh_for_a_deactivated_account_is_403(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    token = await log_in(client)
    user.is_active = False
    await db_session.flush()

    response = await client.post(REFRESH_URL, headers=with_cookie(token))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_disabled"


# --- Reuse alarm (NFR-SEC-03) -----------------------------------------------------


async def test_reusing_an_old_token_revokes_all_the_users_tokens(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    # Two devices are logged in. On the first, the token has been used once already.
    old_token = await log_in(client)
    newest_token = refresh_cookie(await client.post(REFRESH_URL, headers=with_cookie(old_token)))
    other_device_token = await log_in(client)

    # Someone sends the old, already used token again: maybe a thief.
    response = await client.post(REFRESH_URL, headers=with_cookie(old_token))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    for token in (newest_token, other_device_token):
        assert (await row_for(db_session, token)).revoked_at is not None
        again = await client.post(REFRESH_URL, headers=with_cookie(token))
        assert again.status_code == 401


async def test_the_reuse_alarm_is_logged_without_the_token(
    client: AsyncClient, user: User, caplog: pytest.LogCaptureFixture
) -> None:
    old_token = await log_in(client)
    await client.post(REFRESH_URL, headers=with_cookie(old_token))

    with caplog.at_level(logging.WARNING, logger=auth_service.logger.name):
        await client.post(REFRESH_URL, headers=with_cookie(old_token))

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    line = json.loads(JsonFormatter().format(warnings[0]))
    assert line["user_id"] == str(user.id)
    assert old_token not in caplog.text
    assert hash_refresh_token(old_token) not in caplog.text


# --- Log-out ------------------------------------------------------------------------


async def test_log_out_revokes_the_token_and_clears_the_cookie(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    token = await log_in(client)

    response = await client.post(LOGOUT_URL, headers=with_cookie(token))

    assert response.status_code == 204
    set_cookie = response.headers["set-cookie"].lower()
    assert set_cookie.startswith(f'{REFRESH_COOKIE_NAME}="";')
    assert "max-age=0" in set_cookie
    assert "path=/api/v1/auth" in set_cookie
    assert (await row_for(db_session, token)).revoked_at is not None
    after = await client.post(REFRESH_URL, headers=with_cookie(token))
    assert after.status_code == 401


async def test_log_out_twice_is_fine(client: AsyncClient, user: User) -> None:
    token = await log_in(client)

    first = await client.post(LOGOUT_URL, headers=with_cookie(token))
    second = await client.post(LOGOUT_URL, headers=with_cookie(token))

    assert first.status_code == second.status_code == 204


async def test_log_out_without_a_cookie_is_fine(client: AsyncClient) -> None:
    response = await client.post(LOGOUT_URL)

    assert response.status_code == 204


async def test_log_out_does_not_set_off_the_reuse_alarm(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    # Log-out of a token that was already used must not revoke the user's other tokens.
    old_token = await log_in(client)
    newest_token = refresh_cookie(await client.post(REFRESH_URL, headers=with_cookie(old_token)))

    await client.post(LOGOUT_URL, headers=with_cookie(old_token))

    assert (await row_for(db_session, newest_token)).revoked_at is None


# --- Deleting a user ------------------------------------------------------------------


async def test_deleting_a_user_deletes_their_tokens(
    client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await log_in(client)

    await db_session.execute(delete(User).where(User.id == user.id))

    assert (await db_session.scalars(select(RefreshToken))).all() == []


# --- Two refreshes at the same moment -----------------------------------------------
#
# These tests need real, separate database connections that really commit, like two
# requests on a real server. So they do not use db_session (which rolls everything
# back): they save a user for real and delete it at the end (its tokens go with it).


@pytest.fixture
async def saved_token(clean_redis: None) -> AsyncIterator[str]:
    """A committed user, logged in. Returns the refresh token; cleans up afterwards."""
    factory = get_session_factory()
    async with factory() as session:
        saved_user = await create_user(
            session,
            email="concurrency@example.com",
            password_hash=await hash_password(PASSWORD),
            display_name="Concurrency",
        )
        await session.commit()
    async with factory() as session:
        tokens = await auth_service.log_in(
            session,
            get_redis(),
            LoginRequest(email="concurrency@example.com", password=PASSWORD),
            ip="127.0.0.1",
        )
    try:
        yield tokens.refresh_token
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == saved_user.id))
            await session.commit()


async def test_refresh_waits_while_another_request_holds_the_token(saved_token: str) -> None:
    # This is what stops two refreshes from both succeeding: while one request holds
    # the token's row, the other must wait. We prove it waits by giving it a short
    # lock timeout: it fails with "lock timeout" instead of going ahead.
    factory = get_session_factory()
    async with factory() as holder, factory() as other:
        await get_refresh_token_for_update(holder, hash_refresh_token(saved_token))

        await other.execute(text("SET LOCAL lock_timeout = '100ms'"))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await auth_service.refresh(other, saved_token)


async def test_two_refreshes_at_once_cannot_both_succeed(saved_token: str) -> None:
    factory = get_session_factory()
    results: list[str] = []

    async def try_refresh() -> None:
        async with factory() as session:
            try:
                await auth_service.refresh(session, saved_token)
                results.append("ok")
            except UnauthorizedError:
                results.append("401")

    async with anyio.create_task_group() as group:
        group.start_soon(try_refresh)
        group.start_soon(try_refresh)

    assert sorted(results) == ["401", "ok"]

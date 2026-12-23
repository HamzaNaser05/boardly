"""Tests for POST /api/v1/auth/sign-up (FR-AUTH-01, FR-AUTH-02, FR-AUTH-07, NFR-SEC-01)."""

import logging
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import USER_GROUP_KEY
from app.core.redis import get_redis
from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, verify_password
from app.models.permission_group import PermissionGroup
from app.models.user import DISPLAY_NAME_MAX_LENGTH
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.users import get_user_by_email
from app.schemas.user import UserCreate
from app.services import auth as auth_service

pytestmark = pytest.mark.anyio

URL = "/api/v1/auth/sign-up"
PASSWORD = "a-good-long-password"


def form(**changes: Any) -> dict[str, Any]:
    """A valid sign-up form, with some fields changed."""
    return {"email": "hamza@example.com", "display_name": "Hamza", "password": PASSWORD} | changes


async def test_sign_up_creates_an_unverified_account(client: AsyncClient) -> None:
    response = await client.post(URL, json=form())

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "display_name", "is_verified", "created_at"}
    assert body["email"] == "hamza@example.com"
    assert body["display_name"] == "Hamza"
    assert body["is_verified"] is False


async def test_the_password_is_stored_as_a_hash(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await client.post(URL, json=form())

    user = await get_user_by_email(db_session, "hamza@example.com")
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert await verify_password(user.password_hash, PASSWORD)


async def test_the_password_never_appears_in_the_response_or_the_logs(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = await client.post(URL, json=form())

    assert PASSWORD not in response.text
    assert PASSWORD not in caplog.text


async def test_spaces_around_the_display_name_are_removed(client: AsyncClient) -> None:
    response = await client.post(URL, json=form(display_name="  Hamza  "))

    assert response.json()["display_name"] == "Hamza"


@pytest.mark.parametrize(
    "password",
    ["a" * PASSWORD_MIN_LENGTH, "a" * PASSWORD_MAX_LENGTH],
    ids=["shortest allowed", "longest allowed"],
)
async def test_passwords_at_the_length_limits_are_accepted(
    client: AsyncClient, password: str
) -> None:
    response = await client.post(URL, json=form(password=password))

    assert response.status_code == 201


async def test_an_email_already_used_in_other_case_is_rejected(client: AsyncClient) -> None:
    await client.post(URL, json=form(email="hamza@example.com"))

    response = await client.post(URL, json=form(email="HAMZA@example.com"))

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_two_sign_ups_at_the_same_moment_get_email_taken(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await client.post(URL, json=form())

    # Pretend the "is the email free?" check ran before the first sign-up was saved,
    # so only the database's unique rule can stop the second one.
    async def nobody_found(*args: Any) -> None:
        return None

    monkeypatch.setattr(auth_service, "get_user_by_email", nobody_found)

    response = await client.post(URL, json=form())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    ("changes", "wrong_field"),
    [
        ({"email": "not-an-email"}, "body.email"),
        ({"display_name": "   "}, "body.display_name"),
        ({"display_name": "a" * (DISPLAY_NAME_MAX_LENGTH + 1)}, "body.display_name"),
        ({"password": "a" * (PASSWORD_MIN_LENGTH - 1)}, "body.password"),
        ({"password": "a" * (PASSWORD_MAX_LENGTH + 1)}, "body.password"),
        ({"is_verified": True}, "body.is_verified"),
    ],
    ids=[
        "bad email",
        "empty display name",
        "display name too long",
        "password too short",
        "password too long",
        "unknown field",
    ],
)
async def test_invalid_sign_up_is_rejected(
    client: AsyncClient, changes: dict[str, Any], wrong_field: str
) -> None:
    response = await client.post(URL, json=form(**changes))

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [item["field"] for item in error["details"]] == [wrong_field]


async def test_a_missing_field_is_rejected(client: AsyncClient) -> None:
    incomplete = form()
    del incomplete["password"]

    response = await client.post(URL, json=incomplete)

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.password"


async def test_a_new_account_gets_the_system_user_group(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post(URL, json=form())

    rows = await db_session.execute(
        select(PermissionGroup.key, UserGroupAssignment.board_id, UserGroupAssignment.granted_by)
        .join(UserGroupAssignment, UserGroupAssignment.group_id == PermissionGroup.id)
        .where(UserGroupAssignment.user_id == response.json()["id"])
    )
    # One group: the User group, on no board (system-wide), given automatically.
    assert [tuple(row) for row in rows] == [(USER_GROUP_KEY, None, None)]


async def test_sign_up_stops_when_the_user_group_is_missing(
    db_session: AsyncSession, clean_redis: None
) -> None:
    # Only possible if the seed never ran. The account must not be left without a group.
    await db_session.execute(delete(PermissionGroup).where(PermissionGroup.key == USER_GROUP_KEY))

    with pytest.raises(RuntimeError, match="run the seed"):
        await auth_service.sign_up(
            db_session,
            get_redis(),
            UserCreate(email="a@example.com", display_name="A", password=PASSWORD),
            ip="127.0.0.1",
        )

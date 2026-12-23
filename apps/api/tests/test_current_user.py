"""Tests for the permissions in GET and PATCH /users/me: they decide if the web app shows the
admin pages (FR-ADM-07)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.permissions import PermissionKey
from tests.test_boards_api import auth, board_owned_by, make_user

pytestmark = pytest.mark.anyio

ME_URL = "/api/v1/users/me"


@pytest.mark.parametrize(
    ("group_key", "expected"),
    [
        (SUPER_ADMIN_GROUP_KEY, [key.value for key in PermissionKey]),
        (AUDITOR_GROUP_KEY, ["board.view", "user.view", "group.view", "activity.read"]),
        (USER_GROUP_KEY, ["board.create"]),
    ],
)
async def test_the_permissions_of_the_system_groups(
    client: AsyncClient, db_session: AsyncSession, group_key: str, expected: list[str]
) -> None:
    user = await make_user(db_session, system_group=group_key)

    read = await client.get(ME_URL, headers=auth(user))
    # The web app keeps the answer to a change as the current user, so it needs them too.
    changed = await client.patch(ME_URL, json={"display_name": "New"}, headers=auth(user))

    assert read.json()["permissions"] == expected
    assert changed.json()["permissions"] == expected


async def test_a_role_on_a_board_does_not_count(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session)
    await board_owned_by(db_session, owner)

    response = await client.get(ME_URL, headers=auth(owner))

    assert response.json()["permissions"] == ["board.create"]

"""Tests for reading the members of a board (FR-CRD-06, FR-BRD-05, FR-ADM-05).

Every built-in group is tried, as the Definition of Done asks.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio


def members_url(board_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/members"


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_read_the_members(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(members_url(board.id), headers=auth(member))

    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {str(owner.id), str(member.id)}


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_super_admin_and_an_auditor_can_read_them_but_are_not_members(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(members_url(board.id), headers=auth(reader))

    assert response.status_code == 200
    # The whole answer: only these three fields, so no email.
    assert response.json() == [{"id": str(owner.id), "display_name": "owner", "role": "owner"}]


async def test_the_owner_comes_first_then_by_role_and_by_name(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "zoe")
    board = await board_owned_by(db_session, owner)
    # Added in a mixed order on purpose. "Bob" has a capital: it must not change the order.
    for name, group_key in [
        ("adam", BOARD_VIEWER_GROUP_KEY),
        ("carl", BOARD_EDITOR_GROUP_KEY),
        ("mia", BOARD_ADMIN_GROUP_KEY),
        ("Bob", BOARD_EDITOR_GROUP_KEY),
        ("alan", BOARD_EDITOR_GROUP_KEY),
    ]:
        await give(db_session, await make_user(db_session, name), group_key, board)

    response = await client.get(members_url(board.id), headers=auth(owner))

    assert [(item["display_name"], item["role"]) for item in response.json()] == [
        ("zoe", "owner"),
        ("mia", "admin"),
        ("alan", "editor"),
        ("Bob", "editor"),
        ("carl", "editor"),
        ("adam", "viewer"),
    ]


async def test_the_members_and_roles_of_another_board_are_not_mixed_in(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    other_owner = await make_user(db_session, "other")
    board = await board_owned_by(db_session, owner)
    other_board = await board_owned_by(db_session, other_owner, "Other board")
    # The owner of this board is only a viewer on the other one.
    await give(db_session, owner, BOARD_VIEWER_GROUP_KEY, other_board)

    response = await client.get(members_url(board.id), headers=auth(owner))

    assert [(item["id"], item["role"]) for item in response.json()] == [(str(owner.id), "owner")]


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.get(members_url(board.id), headers=auth(stranger))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    user = await make_user(db_session, system_group=system_group)

    response = await client.get(members_url(uuid.uuid4()), headers=auth(user))

    assert response.status_code == 404


async def test_reading_the_members_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(members_url(uuid.uuid4()))

    assert response.status_code == 401

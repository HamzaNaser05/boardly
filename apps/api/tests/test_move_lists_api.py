"""Tests for moving a list (FR-LST-04, FR-RT-06, FR-ADM-05).

Every built-in group is tried, as the Definition of Done asks.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.redis import get_redis
from app.core.tokens import INVITATION_LIFETIME
from app.models.board import Board
from app.models.list import List
from app.models.user import User
from app.repositories.boards import get_board_for_update
from app.repositories.invitations import create_invitation
from app.repositories.permissions import get_group_by_key
from app.schemas.list import ListMove
from app.services import lists as lists_service
from tests.helpers import SavedBoard, make_list
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

CAN_MOVE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY]


def move_url(board_id: uuid.UUID, list_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/lists/{list_id}/move"


async def board_with_abc(session: AsyncSession, owner: User) -> tuple[Board, List, List, List]:
    """A board with the lists A, B and C, in this order."""
    board = await board_owned_by(session, owner)
    a = await make_list(session, board, "A", Decimal(1000))
    b = await make_list(session, board, "B", Decimal(2000))
    c = await make_list(session, board, "C", Decimal(3000))
    return board, a, b, c


async def titles(client: AsyncClient, board: Board, user: User) -> list[str]:
    """The titles in the order the API gives them, like after a page refresh."""
    response = await client.get(f"/api/v1/boards/{board.id}/lists", headers=auth(user))
    return [list_["title"] for list_ in response.json()]


# --- Who may move a list ---


@pytest.mark.parametrize("group_key", CAN_MOVE)
async def test_an_owner_an_admin_and_an_editor_can_move_a_list(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, a, b, _ = await board_with_abc(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.post(
        move_url(board.id, a.id), json={"after_list_id": str(b.id)}, headers=auth(member)
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(a.id)
    assert "position" not in response.json()
    assert await titles(client, board, member) == ["B", "A", "C"]


async def test_a_super_admin_can_move_a_list_on_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _, _, c = await board_with_abc(db_session, owner)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        move_url(board.id, c.id), json={"after_list_id": None}, headers=auth(admin)
    )

    assert response.status_code == 200
    assert await titles(client, board, owner) == ["C", "A", "B"]


async def test_a_viewer_cannot_move_a_list(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, _, _, c = await board_with_abc(db_session, owner)
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.post(
        move_url(board.id, c.id), json={"after_list_id": None}, headers=auth(viewer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await titles(client, board, owner) == ["A", "B", "C"]


async def test_an_auditor_cannot_move_a_list(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, _, _, c = await board_with_abc(db_session, owner)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.post(
        move_url(board.id, c.id), json={"after_list_id": None}, headers=auth(auditor)
    )

    assert response.status_code == 403
    assert await titles(client, board, owner) == ["A", "B", "C"]


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_moving_a_list(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, _, _, c = await board_with_abc(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.post(
        move_url(board.id, c.id), json={"after_list_id": None}, headers=auth(stranger)
    )

    assert response.status_code == 404
    assert await titles(client, board, owner) == ["A", "B", "C"]


async def test_moving_a_list_needs_a_token(client: AsyncClient) -> None:
    response = await client.post(move_url(uuid.uuid4(), uuid.uuid4()), json={"after_list_id": None})

    assert response.status_code == 401


# --- Where the list goes ---


# Which list moves, after which one (None = first), and the order that must come out.
@pytest.mark.parametrize(
    ("moved", "after", "expected"),
    [
        ("C", None, ["C", "A", "B"]),
        ("A", "B", ["B", "A", "C"]),
        ("A", "C", ["B", "C", "A"]),
        ("C", "A", ["A", "C", "B"]),
        # Dropped where it already was.
        ("B", "A", ["A", "B", "C"]),
        ("A", None, ["A", "B", "C"]),
    ],
)
async def test_the_list_goes_to_the_chosen_place(
    client: AsyncClient,
    db_session: AsyncSession,
    moved: str,
    after: str | None,
    expected: list[str],
) -> None:
    owner = await make_user(db_session, "owner")
    board, *lists = await board_with_abc(db_session, owner)
    ids = {list_.title: str(list_.id) for list_ in lists}

    response = await client.post(
        move_url(board.id, uuid.UUID(ids[moved])),
        json={"after_list_id": ids[after] if after else None},
        headers=auth(owner),
    )

    assert response.status_code == 200
    assert await titles(client, board, owner) == expected


async def test_when_there_is_no_room_the_lists_are_numbered_again(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    a = await make_list(db_session, board, "A", Decimal("1"))
    b = await make_list(db_session, board, "B", Decimal("1.0001"))
    c = await make_list(db_session, board, "C", Decimal("2"))
    b_updated_at = b.updated_at

    response = await client.post(
        move_url(board.id, c.id), json={"after_list_id": str(a.id)}, headers=auth(owner)
    )

    assert response.status_code == 200
    assert await titles(client, board, owner) == ["A", "C", "B"]
    for list_ in (a, b, c):
        await db_session.refresh(list_)
    assert [a.position, c.position, b.position] == [1024, 1536, 2048]
    assert b.updated_at == b_updated_at


# --- What is refused ---


async def test_moving_a_list_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.post(
        move_url(board.id, uuid.uuid4()), json={"after_list_id": None}, headers=auth(owner)
    )

    assert response.status_code == 404


async def test_a_super_admin_gets_404_on_a_board_that_does_not_exist(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        move_url(uuid.uuid4(), uuid.uuid4()), json={"after_list_id": None}, headers=auth(admin)
    )

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Board not found."


async def test_a_list_of_another_board_cannot_be_moved(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "Mine")
    other_board = await board_owned_by(db_session, owner, "Other")
    other_list = await make_list(db_session, other_board)

    response = await client.post(
        move_url(my_board.id, other_list.id), json={"after_list_id": None}, headers=auth(owner)
    )

    assert response.status_code == 404


async def test_a_neighbour_that_is_not_on_the_board_gets_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, a, _, _ = await board_with_abc(db_session, owner)
    other_board = await board_owned_by(db_session, owner, "Other")
    other_list = await make_list(db_session, other_board)

    # A deleted (unknown) list, a list of another board, and the moved list itself.
    for after_id in (uuid.uuid4(), other_list.id, a.id):
        response = await client.post(
            move_url(board.id, a.id), json={"after_list_id": str(after_id)}, headers=auth(owner)
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"

    assert await titles(client, board, owner) == ["A", "B", "C"]


@pytest.mark.parametrize(
    "body",
    [
        # Forgetting the neighbour must not mean "first".
        {},
        {"after_list_id": "not-a-uuid"},
        {"after_list_id": None, "position": 5},
    ],
)
async def test_a_bad_body_is_rejected(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board, _, _, c = await board_with_abc(db_session, owner)

    response = await client.post(move_url(board.id, c.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert await titles(client, board, owner) == ["A", "B", "C"]


# --- Two moves at the same moment (real, separate connections: see saved_board) ---


async def test_a_move_waits_while_another_move_holds_the_board(saved_board: SavedBoard) -> None:
    # This is what stops two moves from choosing the same position. We prove it waits by
    # giving it a short lock timeout.
    factory = get_session_factory()
    async with factory() as holder, factory() as other:
        await get_board_for_update(holder, saved_board.board_id)

        await other.execute(text("SET LOCAL lock_timeout = '100ms'"))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await lists_service.move_list(
                other,
                get_redis(),
                User(id=uuid.uuid4()),
                saved_board.board_id,
                saved_board.list_id,
                ListMove(after_list_id=None),
            )


async def test_an_invitation_being_sent_does_not_block_moving_lists(
    saved_board: SavedBoard,
) -> None:
    # The invitation is added, then its email is sent, then it is saved. Moving a list must
    # not wait for the mail server.
    factory = get_session_factory()
    async with factory() as sender, factory() as mover:
        board = await sender.get(Board, saved_board.board_id)
        group = await get_group_by_key(sender, BOARD_EDITOR_GROUP_KEY)
        assert board is not None and group is not None
        now = datetime.now(UTC)
        await create_invitation(
            sender,
            board_id=board.id,
            invited_by=board.owner_id,
            email="guest@example.com",
            group_id=group.id,
            token_hash="not-committed",
            sent_at=now,
            expires_at=now + INVITATION_LIFETIME,
        )

        await mover.execute(text("SET LOCAL lock_timeout = '100ms'"))
        locked = await get_board_for_update(mover, saved_board.board_id)

    assert locked is not None

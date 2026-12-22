"""Tests for moving a card (FR-RT-01, FR-RT-03, FR-RT-06, FR-CRD-08, FR-ADM-05).

Every built-in group is tried, as the Definition of Done asks.
"""

import uuid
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
from app.models.board import Board
from app.models.card import Card
from app.models.list import List
from app.models.user import User
from app.repositories.cards import save_positions
from app.repositories.lists import get_list
from app.schemas.card import CardMove
from app.services import cards as cards_service
from tests.helpers import SavedBoard, make_card, make_list
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

CAN_MOVE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY]


def move_url(board_id: uuid.UUID, card_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/cards/{card_id}/move"


def move_body(list_: List, after: Card | None = None, version: int = 1) -> dict[str, object]:
    return {
        "version": version,
        "list_id": str(list_.id),
        "after_card_id": str(after.id) if after else None,
    }


async def list_with_abc(session: AsyncSession, board: Board) -> tuple[List, Card, Card, Card]:
    """A list with the cards A, B and C, in this order."""
    list_ = await make_list(session, board)
    a = await make_card(session, list_, "A", Decimal(1000))
    b = await make_card(session, list_, "B", Decimal(2000))
    c = await make_card(session, list_, "C", Decimal(3000))
    return list_, a, b, c


async def titles(client: AsyncClient, list_: List, user: User) -> list[str]:
    """The cards of a list in the order the API gives them, like after a page refresh."""
    response = await client.get(f"/api/v1/boards/{list_.board_id}/cards", headers=auth(user))
    return [card["title"] for card in response.json() if card["list_id"] == str(list_.id)]


# --- Who may move a card ---


@pytest.mark.parametrize("group_key", CAN_MOVE)
async def test_an_owner_an_admin_and_an_editor_can_move_a_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, a, b, _ = await list_with_abc(db_session, board)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.post(
        move_url(board.id, a.id), json=move_body(list_, after=b), headers=auth(member)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(a.id)
    assert body["version"] == 2
    assert "position" not in body
    assert await titles(client, list_, member) == ["B", "A", "C"]


async def test_a_super_admin_can_move_a_card_on_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, _, _, c = await list_with_abc(db_session, board)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        move_url(board.id, c.id), json=move_body(list_), headers=auth(admin)
    )

    assert response.status_code == 200
    assert await titles(client, list_, owner) == ["C", "A", "B"]


async def test_a_viewer_cannot_move_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, _, _, c = await list_with_abc(db_session, board)
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.post(
        move_url(board.id, c.id), json=move_body(list_), headers=auth(viewer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await titles(client, list_, owner) == ["A", "B", "C"]


async def test_an_auditor_cannot_move_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, _, _, c = await list_with_abc(db_session, board)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.post(
        move_url(board.id, c.id), json=move_body(list_), headers=auth(auditor)
    )

    assert response.status_code == 403
    assert await titles(client, list_, owner) == ["A", "B", "C"]


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_moving_a_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, _, _, c = await list_with_abc(db_session, board)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.post(
        move_url(board.id, c.id), json=move_body(list_), headers=auth(stranger)
    )

    assert response.status_code == 404
    assert await titles(client, list_, owner) == ["A", "B", "C"]


async def test_moving_a_card_needs_a_token(client: AsyncClient) -> None:
    body = {"version": 1, "list_id": str(uuid.uuid4()), "after_card_id": None}

    response = await client.post(move_url(uuid.uuid4(), uuid.uuid4()), json=body)

    assert response.status_code == 401


# --- Where the card goes ---


# Which card moves, after which one (None = first), and the order that must come out.
@pytest.mark.parametrize(
    ("moved", "after", "expected"),
    [
        ("C", None, ["C", "A", "B"]),
        ("A", "B", ["B", "A", "C"]),
        ("A", "C", ["B", "C", "A"]),
        ("C", "A", ["A", "C", "B"]),
        # Dropped where it already was.
        ("B", "A", ["A", "B", "C"]),
    ],
)
async def test_the_card_goes_to_the_chosen_place_in_its_list(
    client: AsyncClient,
    db_session: AsyncSession,
    moved: str,
    after: str | None,
    expected: list[str],
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, *cards = await list_with_abc(db_session, board)
    by_title = {card.title: card for card in cards}

    response = await client.post(
        move_url(board.id, by_title[moved].id),
        json=move_body(list_, after=by_title[after] if after else None),
        headers=auth(owner),
    )

    assert response.status_code == 200
    assert await titles(client, list_, owner) == expected


@pytest.mark.parametrize(
    ("after", "expected"),
    [(None, ["X", "A", "B", "C"]), ("B", ["A", "B", "X", "C"]), ("C", ["A", "B", "C", "X"])],
)
async def test_a_card_can_move_to_another_list(
    client: AsyncClient, db_session: AsyncSession, after: str | None, expected: list[str]
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    target, *cards = await list_with_abc(db_session, board)
    by_title = {card.title: card for card in cards}
    source = await make_list(db_session, board, "Source", Decimal(2))
    card = await make_card(db_session, source, "X", Decimal(1000))

    response = await client.post(
        move_url(board.id, card.id),
        json=move_body(target, after=by_title[after] if after else None),
        headers=auth(owner),
    )

    assert response.status_code == 200
    assert response.json()["list_id"] == str(target.id)
    assert await titles(client, target, owner) == expected
    assert await titles(client, source, owner) == []


async def test_a_card_can_move_to_an_empty_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    source, a, _, _ = await list_with_abc(db_session, board)
    empty = await make_list(db_session, board, "Empty", Decimal(2))

    response = await client.post(
        move_url(board.id, a.id), json=move_body(empty), headers=auth(owner)
    )

    assert response.status_code == 200
    assert await titles(client, empty, owner) == ["A"]
    assert await titles(client, source, owner) == ["B", "C"]


# The second case: two cards with the same position.
@pytest.mark.parametrize("b_position", [Decimal("1.0001"), Decimal("1")])
async def test_when_there_is_no_room_the_cards_are_numbered_again(
    client: AsyncClient, db_session: AsyncSession, b_position: Decimal
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    first, second = sorted(
        [
            await make_card(db_session, list_, "A", Decimal("1")),
            await make_card(db_session, list_, "B", b_position),
        ],
        key=lambda card: (card.position, card.id),
    )
    moved = await make_card(db_session, list_, "Moved", Decimal("2"))
    other_list = await make_list(db_session, board, "Other", Decimal(2))
    bystander = await make_card(db_session, other_list, "Bystander", Decimal("7"))
    second_updated_at = second.updated_at

    response = await client.post(
        move_url(board.id, moved.id), json=move_body(list_, after=first), headers=auth(owner)
    )

    assert response.status_code == 200
    assert await titles(client, list_, owner) == [first.title, "Moved", second.title]
    for card in (first, second, moved, bystander):
        await db_session.refresh(card)
    assert [first.position, moved.position, second.position] == [1024, 1536, 2048]
    # Nobody edited the other cards, so an edit that is open right now must still save.
    assert (first.version, second.version, moved.version) == (1, 1, 2)
    assert second.updated_at == second_updated_at
    # Only this list is numbered again.
    assert bystander.position == 7


async def test_numbering_again_skips_a_card_that_just_left_the_list(
    db_session: AsyncSession,
) -> None:
    # Somebody moved "Left" to another list after we read the positions of this one.
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    stayed = await make_card(db_session, list_, "Stayed", Decimal(1))
    other_list = await make_list(db_session, board, "Other", Decimal(2))
    left = await make_card(db_session, other_list, "Left", Decimal(7))

    await save_positions(db_session, list_.id, {stayed.id: Decimal(1024), left.id: Decimal(2048)})

    await db_session.refresh(stayed)
    await db_session.refresh(left)
    assert stayed.position == 1024
    assert left.position == 7


# --- What is refused ---


async def test_a_stale_version_gets_409_and_moves_nothing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, a, _, c = await list_with_abc(db_session, board)
    first = await client.post(move_url(board.id, c.id), json=move_body(list_), headers=auth(owner))

    second = await client.post(
        move_url(board.id, c.id), json=move_body(list_, after=a, version=1), headers=auth(owner)
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"
    assert second.json()["error"]["details"] == {"current_version": 2}
    assert await titles(client, list_, owner) == ["C", "A", "B"]


async def test_a_neighbour_that_is_not_in_the_target_list_gets_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, a, _, _ = await list_with_abc(db_session, board)
    other_list = await make_list(db_session, board, "Other", Decimal(2))
    other_card = await make_card(db_session, other_list, "X")

    # A deleted (unknown) card, a card that is now in another list, and the moved card itself.
    for after_id in (uuid.uuid4(), other_card.id, a.id):
        response = await client.post(
            move_url(board.id, a.id),
            json={"version": 1, "list_id": str(list_.id), "after_card_id": str(after_id)},
            headers=auth(owner),
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"

    assert await titles(client, list_, owner) == ["A", "B", "C"]


async def test_a_card_cannot_move_to_a_list_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # The user owns both boards, but a card stays on its board.
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, a, _, _ = await list_with_abc(db_session, board)
    other_board = await board_owned_by(db_session, owner, "Other")
    other_list = await make_list(db_session, other_board)

    response = await client.post(
        move_url(board.id, a.id), json=move_body(other_list), headers=auth(owner)
    )

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "List not found."
    assert await titles(client, list_, owner) == ["A", "B", "C"]


async def test_a_card_of_another_board_cannot_be_moved(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "Mine")
    my_list = await make_list(db_session, my_board)
    other_board = await board_owned_by(db_session, owner, "Other")
    other_list, card, _, _ = await list_with_abc(db_session, other_board)

    response = await client.post(
        move_url(my_board.id, card.id), json=move_body(my_list), headers=auth(owner)
    )

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Card not found."
    assert await titles(client, other_list, owner) == ["A", "B", "C"]


@pytest.mark.parametrize(
    "change",
    [
        # Forgetting the neighbour must not mean "first".
        {"after_card_id": ...},
        {"version": ...},
        {"list_id": ...},
        {"version": 0},
        {"list_id": None},
        {"position": 5},
    ],
)
async def test_a_bad_body_is_rejected(
    client: AsyncClient, db_session: AsyncSession, change: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_, _, _, c = await list_with_abc(db_session, board)
    # "..." means: leave this field out.
    body = {key: value for key, value in {**move_body(list_), **change}.items() if value != ...}

    response = await client.post(move_url(board.id, c.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert await titles(client, list_, owner) == ["A", "B", "C"]


# --- Two moves at the same moment (real, separate connections: see saved_board) ---


async def test_a_move_waits_while_another_move_holds_the_list(saved_board: SavedBoard) -> None:
    # This is what stops two moves from choosing the same position. We prove it waits by
    # giving it a short lock timeout.
    factory = get_session_factory()
    async with factory() as holder, factory() as other:
        await get_list(holder, saved_board.board_id, saved_board.list_id, for_update=True)

        await other.execute(text("SET LOCAL lock_timeout = '100ms'"))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await cards_service.move_card(
                other,
                get_redis(),
                User(id=uuid.uuid4()),
                saved_board.board_id,
                saved_board.card_ids[0],
                CardMove(version=1, list_id=saved_board.list_id, after_card_id=None),
            )

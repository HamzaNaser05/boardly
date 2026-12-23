"""Tests for the card endpoints (FR-CRD-01, FR-CRD-03 to FR-CRD-05, FR-CRD-07, FR-CRD-08,
FR-BRD-05, FR-ADM-05).

Every built-in group is tried on every endpoint, as the Definition of Done asks.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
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
from app.core.positions import POSITION_STEP
from app.models.board import Board
from app.models.card import CARD_TITLE_MAX_LENGTH, Card
from app.models.list import List
from app.models.user import User
from app.schemas.card import CARD_DESCRIPTION_MAX_LENGTH
from tests.helpers import make_card, make_list
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio


def cards_url(board_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/cards"


def list_cards_url(board_id: uuid.UUID, list_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/lists/{list_id}/cards"


async def board_with_list(session: AsyncSession, owner: User) -> tuple[Board, List]:
    board = await board_owned_by(session, owner)
    return board, await make_list(session, board)


async def count_cards(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Card)) or 0


async def positions_in_order(session: AsyncSession, list_id: uuid.UUID) -> list[Decimal]:
    rows = await session.scalars(
        select(Card.position).where(Card.list_id == list_id).order_by(Card.position)
    )
    return list(rows)


# --- POST /boards/{board_id}/lists/{list_id}/cards (FR-CRD-01) ---

# Who may add a card: the Owner, the Admin and the Editor. A Viewer is a member, so they
# get 403 (not 404).
CAN_CREATE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY]


@pytest.mark.parametrize("group_key", CAN_CREATE)
async def test_an_owner_an_admin_and_an_editor_can_add_a_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "Write"}, headers=auth(member)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Write"
    assert body["list_id"] == str(list_.id)
    assert body["board_id"] == str(board.id)
    assert body["description"] is None
    assert body["due_date"] is None
    assert body["version"] == 1
    assert "position" not in body
    assert await count_cards(db_session) == 1


async def test_a_super_admin_can_add_a_card_to_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "Write"}, headers=auth(admin)
    )

    assert response.status_code == 201


async def test_a_viewer_cannot_add_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "Write"}, headers=auth(viewer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await count_cards(db_session) == 0


async def test_an_auditor_cannot_add_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "Write"}, headers=auth(auditor)
    )

    assert response.status_code == 403
    assert await count_cards(db_session) == 0


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_adding_a_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "Write"}, headers=auth(stranger)
    )

    assert response.status_code == 404
    assert await count_cards(db_session) == 0


async def test_adding_a_card_to_a_list_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.post(
        list_cards_url(board.id, uuid.uuid4()), json={"title": "Write"}, headers=auth(owner)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_adding_a_card_to_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # A Super Admin passes the permission check for any board ID.
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        list_cards_url(uuid.uuid4(), uuid.uuid4()), json={"title": "Write"}, headers=auth(admin)
    )

    assert response.status_code == 404


async def test_an_editor_cannot_add_a_card_to_a_list_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # The permission check only looks at the board in the URL. The list must belong to it.
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_list = await make_list(db_session, other_board)
    editor = await make_user(db_session, "editor")
    await give(db_session, editor, BOARD_EDITOR_GROUP_KEY, my_board)

    response = await client.post(
        list_cards_url(my_board.id, other_list.id), json={"title": "Sneaky"}, headers=auth(editor)
    )

    assert response.status_code == 404
    assert await count_cards(db_session) == 0


async def test_new_cards_go_to_the_end_of_their_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, first_list = await board_with_list(db_session, owner)
    second_list = await make_list(db_session, board, "Doing", Decimal(2))

    for title in ["A", "B", "C"]:
        await client.post(
            list_cards_url(board.id, first_list.id), json={"title": title}, headers=auth(owner)
        )
    await client.post(
        list_cards_url(board.id, second_list.id), json={"title": "Alone"}, headers=auth(owner)
    )

    assert await positions_in_order(db_session, first_list.id) == [
        POSITION_STEP,
        POSITION_STEP * 2,
        POSITION_STEP * 3,
    ]
    # Each list counts on its own.
    assert await positions_in_order(db_session, second_list.id) == [POSITION_STEP]


async def test_a_new_card_goes_after_the_highest_position(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    await make_card(db_session, list_, "Existing", Decimal("5000.5"))

    await client.post(
        list_cards_url(board.id, list_.id), json={"title": "New"}, headers=auth(owner)
    )

    assert await positions_in_order(db_session, list_.id) == [
        Decimal("5000.5"),
        Decimal("5000.5") + POSITION_STEP,
    ]


async def test_spaces_around_the_title_are_removed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)

    response = await client.post(
        list_cards_url(board.id, list_.id), json={"title": "  Spaced  "}, headers=auth(owner)
    )

    assert response.json()["title"] == "Spaced"


async def test_the_longest_allowed_title_works(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)

    response = await client.post(
        list_cards_url(board.id, list_.id),
        json={"title": "x" * CARD_TITLE_MAX_LENGTH},
        headers=auth(owner),
    )

    assert response.status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": None},
        {"title": "x" * (CARD_TITLE_MAX_LENGTH + 1)},
        {"title": "Fine", "position": 1},
        {"title": "Fine", "board_id": str(uuid.uuid4())},
        {"title": "Fine", "list_id": str(uuid.uuid4())},
        {"title": "Fine", "version": 5},
        {"title": "Fine", "description": "Not yet"},
    ],
)
async def test_a_bad_body_is_rejected_and_nothing_is_saved(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)

    response = await client.post(list_cards_url(board.id, list_.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert await count_cards(db_session) == 0


async def test_adding_a_card_needs_a_token(client: AsyncClient) -> None:
    response = await client.post(
        list_cards_url(uuid.uuid4(), uuid.uuid4()), json={"title": "Write"}
    )

    assert response.status_code == 401


# --- GET /boards/{board_id}/cards (FR-BRD-05) ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_read_the_cards(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    await make_card(db_session, list_, "Write")
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(cards_url(board.id), headers=auth(member))

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["Write"]


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_super_admin_and_an_auditor_can_read_the_cards_of_any_board(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    await make_card(db_session, list_)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(cards_url(board.id), headers=auth(reader))

    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_a_board_without_cards_gives_an_empty_array(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.get(cards_url(board.id), headers=auth(owner))

    assert response.status_code == 200
    assert response.json() == []


async def test_the_cards_of_every_list_come_in_one_answer_in_order_of_position(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, first_list = await board_with_list(db_session, owner)
    second_list = await make_list(db_session, board, "Doing", Decimal(2))
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_list = await make_list(db_session, other_board)
    # Saved out of order on purpose.
    await make_card(db_session, first_list, "Third", Decimal(3))
    await make_card(db_session, first_list, "First", Decimal(1))
    await make_card(db_session, second_list, "Between", Decimal("1.5"))
    await make_card(db_session, other_list, "Not mine", Decimal(2))

    response = await client.get(cards_url(board.id), headers=auth(owner))

    assert [item["title"] for item in response.json()] == ["First", "Between", "Third"]
    list_ids = {item["list_id"] for item in response.json()}
    assert list_ids == {str(first_list.id), str(second_list.id)}


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_reading_the_cards(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    await make_card(db_session, list_, "Secret")
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.get(cards_url(board.id), headers=auth(stranger))

    assert response.status_code == 404
    assert "Secret" not in response.text


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_reading_the_cards_of_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    user = await make_user(db_session, system_group=system_group)

    response = await client.get(cards_url(uuid.uuid4()), headers=auth(user))

    assert response.status_code == 404


async def test_reading_the_cards_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(cards_url(uuid.uuid4()))

    assert response.status_code == 401


# --- GET /boards/{board_id}/cards/{card_id} (FR-CRD-03) ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_read_one_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Write")
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(f"{cards_url(board.id)}/{card.id}", headers=auth(member))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(card.id)
    assert body["title"] == "Write"
    assert body["list_id"] == str(list_.id)
    assert body["version"] == 1


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_super_admin_and_an_auditor_can_read_any_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(f"{cards_url(board.id)}/{card.id}", headers=auth(reader))

    assert response.status_code == 200


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_reading_one_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Secret")
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.get(f"{cards_url(board.id)}/{card.id}", headers=auth(stranger))

    assert response.status_code == 404
    assert "Secret" not in response.text


async def test_reading_a_card_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.get(f"{cards_url(board.id)}/{uuid.uuid4()}", headers=auth(owner))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_a_member_cannot_read_a_card_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_card = await make_card(db_session, await make_list(db_session, other_board), "Secret")
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, my_board)

    response = await client.get(f"{cards_url(my_board.id)}/{other_card.id}", headers=auth(viewer))

    assert response.status_code == 404
    assert "Secret" not in response.text


async def test_an_id_that_is_not_a_uuid_is_a_validation_error_when_reading_a_card(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.get(f"{cards_url(board.id)}/not-a-uuid", headers=auth(owner))

    assert response.status_code == 422


async def test_reading_one_card_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(f"{cards_url(uuid.uuid4())}/{uuid.uuid4()}")

    assert response.status_code == 401


# --- PATCH /boards/{board_id}/cards/{card_id} (FR-CRD-04, FR-CRD-05, FR-CRD-08) ---

# Who may edit a card: everyone who may add one. A Viewer is a member, so they get 403.
CAN_UPDATE = CAN_CREATE


def card_url(board_id: uuid.UUID, card_id: uuid.UUID) -> str:
    return f"{cards_url(board_id)}/{card_id}"


@pytest.mark.parametrize("group_key", CAN_UPDATE)
async def test_an_owner_an_admin_and_an_editor_can_edit_a_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Old title", Decimal(7))
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.patch(
        card_url(board.id, card.id),
        json={
            "version": 1,
            "title": "New title",
            "description": "New description",
            "due_date": "2027-01-15",
        },
        headers=auth(member),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "New title"
    assert body["description"] == "New description"
    assert body["due_date"] == "2027-01-15"
    assert body["version"] == 2
    await db_session.refresh(card)
    assert card.title == "New title"
    assert card.due_date == date(2027, 1, 15)
    # Editing does not move the card.
    assert card.position == Decimal(7)
    assert card.list_id == list_.id
    assert card.board_id == board.id


async def test_a_super_admin_can_edit_any_card(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "By root"}, headers=auth(admin)
    )

    assert response.status_code == 200


async def test_a_viewer_cannot_edit_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Old title")
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "Hacked"}, headers=auth(viewer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    await db_session.refresh(card)
    assert card.title == "Old title"
    assert card.version == 1


async def test_an_auditor_cannot_edit_a_card(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Old title")
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "Hacked"}, headers=auth(auditor)
    )

    assert response.status_code == 403
    await db_session.refresh(card)
    assert card.title == "Old title"


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_editing_a_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Old title")
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "Hacked"}, headers=auth(stranger)
    )

    assert response.status_code == 404
    await db_session.refresh(card)
    assert card.title == "Old title"


async def test_editing_a_card_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.patch(
        card_url(board.id, uuid.uuid4()), json={"version": 1, "title": "x"}, headers=auth(owner)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_an_editor_cannot_edit_a_card_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # The permission check only looks at the board in the URL. The card must belong to it.
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_card = await make_card(db_session, await make_list(db_session, other_board), "Not yours")
    editor = await make_user(db_session, "editor")
    await give(db_session, editor, BOARD_EDITOR_GROUP_KEY, my_board)

    response = await client.patch(
        card_url(my_board.id, other_card.id),
        json={"version": 1, "title": "Hacked"},
        headers=auth(editor),
    )

    assert response.status_code == 404
    await db_session.refresh(other_card)
    assert other_card.title == "Not yours"
    assert other_card.version == 1


async def test_only_the_fields_that_are_sent_change(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Title")
    card.description = "Description"
    card.due_date = date(2027, 2, 1)
    await db_session.flush()
    headers = auth(owner)

    only_title = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "Renamed"}, headers=headers
    )
    assert only_title.json()["title"] == "Renamed"
    assert only_title.json()["description"] == "Description"
    assert only_title.json()["due_date"] == "2027-02-01"

    only_due_date = await client.patch(
        card_url(board.id, card.id), json={"version": 2, "due_date": "2027-03-01"}, headers=headers
    )
    assert only_due_date.json()["title"] == "Renamed"
    assert only_due_date.json()["description"] == "Description"
    assert only_due_date.json()["due_date"] == "2027-03-01"


@pytest.mark.parametrize("empty", [None, "", "   "])
async def test_the_description_can_be_removed(
    client: AsyncClient, db_session: AsyncSession, empty: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card.description = "Old description"
    await db_session.flush()

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "description": empty}, headers=auth(owner)
    )

    assert response.status_code == 200
    assert response.json()["description"] is None


async def test_the_due_date_can_be_set_changed_and_cleared(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    url = card_url(board.id, card.id)
    headers = auth(owner)

    set_it = await client.patch(url, json={"version": 1, "due_date": "2027-01-15"}, headers=headers)
    change_it = await client.patch(
        url, json={"version": 2, "due_date": "2027-01-20"}, headers=headers
    )
    clear_it = await client.patch(url, json={"version": 3, "due_date": None}, headers=headers)

    assert set_it.json()["due_date"] == "2027-01-15"
    assert change_it.json()["due_date"] == "2027-01-20"
    assert clear_it.json()["due_date"] is None
    assert clear_it.json()["version"] == 4


async def test_spaces_around_the_new_title_are_removed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)

    response = await client.patch(
        card_url(board.id, card.id),
        json={"version": 1, "title": "  Spaced  "},
        headers=auth(owner),
    )

    assert response.json()["title"] == "Spaced"


async def test_the_longest_allowed_title_and_description_work(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)

    response = await client.patch(
        card_url(board.id, card.id),
        json={
            "version": 1,
            "title": "x" * CARD_TITLE_MAX_LENGTH,
            "description": "y" * CARD_DESCRIPTION_MAX_LENGTH,
        },
        headers=auth(owner),
    )

    assert response.status_code == 200


# The version check (FR-CRD-08)


async def test_every_edit_adds_one_to_the_version(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    url = card_url(board.id, card.id)

    first = await client.patch(url, json={"version": 1, "title": "A"}, headers=auth(owner))
    second = await client.patch(url, json={"version": 2, "title": "B"}, headers=auth(owner))
    read = await client.get(url, headers=auth(owner))

    assert first.json()["version"] == 2
    assert second.json()["version"] == 3
    assert read.json()["version"] == 3


async def test_a_second_save_with_the_same_version_is_rejected_with_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # Ada and Grace both opened the card at version 1. Ada saves first. Grace's save must
    # not overwrite Ada's work.
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Original")
    grace = await make_user(db_session, "grace")
    await give(db_session, grace, BOARD_EDITOR_GROUP_KEY, board)
    url = card_url(board.id, card.id)

    ada_saves = await client.patch(
        url, json={"version": 1, "title": "Ada's title"}, headers=auth(owner)
    )
    grace_saves = await client.patch(
        url, json={"version": 1, "title": "Grace's title"}, headers=auth(grace)
    )

    assert ada_saves.status_code == 200
    assert grace_saves.status_code == 409
    error = grace_saves.json()["error"]
    assert error["code"] == "conflict"
    # Grace's app can tell she must reload: the card is now at version 2.
    assert error["details"] == {"current_version": 2}
    await db_session.refresh(card)
    assert card.title == "Ada's title"
    assert card.version == 2


async def test_a_version_from_the_future_is_rejected_with_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Original")

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 99, "title": "New"}, headers=auth(owner)
    )

    assert response.status_code == 409
    await db_session.refresh(card)
    assert card.title == "Original"
    assert card.version == 1


async def test_a_version_too_big_for_the_database_is_wrong_input_and_not_a_crash(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 10**30, "title": "B"}, headers=auth(owner)
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_a_viewer_with_a_stale_version_gets_403_not_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # The permission is checked first, so the version does not tell a Viewer anything.
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.patch(
        card_url(board.id, card.id), json={"version": 99, "title": "x"}, headers=auth(viewer)
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"version": 1},
        {"title": "No version"},
        {"version": 0, "title": "Fine"},
        {"version": -1, "title": "Fine"},
        {"version": "one", "title": "Fine"},
        {"version": None, "title": "Fine"},
        {"version": 1, "title": None},
        {"version": 1, "title": ""},
        {"version": 1, "title": "   "},
        {"version": 1, "title": "x" * (CARD_TITLE_MAX_LENGTH + 1)},
        {"version": 1, "description": "x" * (CARD_DESCRIPTION_MAX_LENGTH + 1)},
        {"version": 1, "due_date": "not a date"},
        {"version": 1, "due_date": "2027-13-45"},
        {"version": 1, "title": "Fine", "list_id": str(uuid.uuid4())},
        {"version": 1, "title": "Fine", "board_id": str(uuid.uuid4())},
        {"version": 1, "title": "Fine", "position": 1},
        {"version": 1, "title": "Fine", "id": str(uuid.uuid4())},
    ],
)
async def test_a_bad_edit_is_rejected_and_nothing_changes(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_, "Old title")

    response = await client.patch(card_url(board.id, card.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    await db_session.refresh(card)
    assert card.title == "Old title"
    assert card.version == 1
    assert card.list_id == list_.id


async def test_an_id_that_is_not_a_uuid_is_a_validation_error_when_editing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.patch(
        f"{cards_url(board.id)}/not-a-uuid", json={"version": 1, "title": "x"}, headers=auth(owner)
    )

    assert response.status_code == 422


async def test_editing_a_card_needs_a_token(client: AsyncClient) -> None:
    response = await client.patch(
        card_url(uuid.uuid4(), uuid.uuid4()), json={"version": 1, "title": "x"}
    )

    assert response.status_code == 401


# --- DELETE /boards/{board_id}/cards/{card_id} (FR-CRD-07) ---

# Who may delete a card: the Owner and the Admin. An Editor and a Viewer are members, so
# they get 403.
CAN_DELETE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY]
CANNOT_DELETE = [BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]


@pytest.mark.parametrize("group_key", CAN_DELETE)
async def test_an_owner_and_an_admin_can_delete_a_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card_id = card.id
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.delete(card_url(board.id, card_id), headers=auth(member))

    assert response.status_code == 204
    assert response.content == b""
    db_session.expire_all()
    assert await db_session.get(Card, card_id) is None


async def test_a_super_admin_can_delete_any_card(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card_id = card.id
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.delete(card_url(board.id, card_id), headers=auth(admin))

    assert response.status_code == 204
    db_session.expire_all()
    assert await db_session.get(Card, card_id) is None


@pytest.mark.parametrize("group_key", CANNOT_DELETE)
async def test_an_editor_and_a_viewer_cannot_delete_a_card(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card_id = card.id
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.delete(card_url(board.id, card_id), headers=auth(member))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    db_session.expire_all()
    assert await db_session.get(Card, card_id) is not None


async def test_an_auditor_cannot_delete_a_card(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card_id = card.id
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.delete(card_url(board.id, card_id), headers=auth(auditor))

    assert response.status_code == 403
    db_session.expire_all()
    assert await db_session.get(Card, card_id) is not None


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_deleting_a_card(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    card_id = card.id
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.delete(card_url(board.id, card_id), headers=auth(stranger))

    assert response.status_code == 404
    db_session.expire_all()
    assert await db_session.get(Card, card_id) is not None


async def test_deleting_a_card_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)

    response = await client.delete(card_url(board.id, uuid.uuid4()), headers=auth(owner))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_an_admin_cannot_delete_a_card_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_card = await make_card(db_session, await make_list(db_session, other_board), "Not yours")
    other_card_id = other_card.id
    admin = await make_user(db_session, "admin")
    await give(db_session, admin, BOARD_ADMIN_GROUP_KEY, my_board)

    response = await client.delete(card_url(my_board.id, other_card_id), headers=auth(admin))

    assert response.status_code == 404
    db_session.expire_all()
    assert await db_session.get(Card, other_card_id) is not None


async def test_deleting_a_card_leaves_the_other_cards_alone(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    doomed = await make_card(db_session, list_, "Doomed", Decimal(1))
    await make_card(db_session, list_, "Kept", Decimal(2))

    response = await client.delete(card_url(board.id, doomed.id), headers=auth(owner))

    assert response.status_code == 204
    remaining = await client.get(cards_url(board.id), headers=auth(owner))
    assert [item["title"] for item in remaining.json()] == ["Kept"]


async def test_deleting_a_card_needs_a_token(client: AsyncClient) -> None:
    response = await client.delete(card_url(uuid.uuid4(), uuid.uuid4()))

    assert response.status_code == 401

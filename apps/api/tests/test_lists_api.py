"""Tests for the list endpoints (FR-LST-01 to FR-LST-03, FR-BRD-05, FR-ADM-05).

Every built-in group is tried on every endpoint, as the Definition of Done asks.
"""

import uuid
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
from app.models.list import LIST_TITLE_MAX_LENGTH, List
from app.services.lists import LIST_POSITION_STEP
from tests.helpers import make_list
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio


def lists_url(board_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/lists"


async def count_lists(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(List)) or 0


async def positions_in_order(session: AsyncSession, board_id: uuid.UUID) -> list[Decimal]:
    rows = await session.scalars(
        select(List.position).where(List.board_id == board_id).order_by(List.position)
    )
    return list(rows)


# --- POST /boards/{board_id}/lists (FR-LST-01) ---

# Who may add a list: the Owner, the Admin and the Editor. A Viewer is a member, so they
# get 403 (not 404).
CAN_CREATE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY]


@pytest.mark.parametrize("group_key", CAN_CREATE)
async def test_an_owner_an_admin_and_an_editor_can_add_a_list(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.post(lists_url(board.id), json={"title": "To do"}, headers=auth(member))

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "To do"
    assert body["board_id"] == str(board.id)
    assert "position" not in body
    assert await count_lists(db_session) == 1


async def test_a_super_admin_can_add_a_list_to_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(lists_url(board.id), json={"title": "To do"}, headers=auth(admin))

    assert response.status_code == 201


async def test_a_viewer_cannot_add_a_list(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.post(lists_url(board.id), json={"title": "To do"}, headers=auth(viewer))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await count_lists(db_session) == 0


async def test_an_auditor_cannot_add_a_list(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.post(
        lists_url(board.id), json={"title": "To do"}, headers=auth(auditor)
    )

    assert response.status_code == 403
    assert await count_lists(db_session) == 0


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_adding_a_list(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.post(
        lists_url(board.id), json={"title": "To do"}, headers=auth(stranger)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert await count_lists(db_session) == 0


async def test_adding_a_list_to_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # A Super Admin passes the permission check for any board ID, so the service has to
    # answer 404 itself (and not fail on the foreign key).
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.post(
        lists_url(uuid.uuid4()), json={"title": "To do"}, headers=auth(admin)
    )

    assert response.status_code == 404


async def test_new_lists_go_to_the_end_with_a_step_between_them(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    other_board = await board_owned_by(db_session, owner, "Other board")

    for title in ["First", "Second", "Third"]:
        await client.post(lists_url(board.id), json={"title": title}, headers=auth(owner))
    await client.post(lists_url(other_board.id), json={"title": "Alone"}, headers=auth(owner))

    assert await positions_in_order(db_session, board.id) == [
        LIST_POSITION_STEP,
        LIST_POSITION_STEP * 2,
        LIST_POSITION_STEP * 3,
    ]
    # Each board counts on its own.
    assert await positions_in_order(db_session, other_board.id) == [LIST_POSITION_STEP]


async def test_a_new_list_goes_after_the_highest_position(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    await make_list(db_session, board, "Existing", Decimal("5000.5"))

    await client.post(lists_url(board.id), json={"title": "New"}, headers=auth(owner))

    assert await positions_in_order(db_session, board.id) == [
        Decimal("5000.5"),
        Decimal("5000.5") + LIST_POSITION_STEP,
    ]


async def test_spaces_around_the_title_are_removed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.post(
        lists_url(board.id), json={"title": "  Doing  "}, headers=auth(owner)
    )

    assert response.json()["title"] == "Doing"


async def test_the_longest_allowed_title_works(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.post(
        lists_url(board.id), json={"title": "x" * LIST_TITLE_MAX_LENGTH}, headers=auth(owner)
    )

    assert response.status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": None},
        {"title": "x" * (LIST_TITLE_MAX_LENGTH + 1)},
        {"title": "Fine", "position": 1},
        {"title": "Fine", "board_id": str(uuid.uuid4())},
    ],
)
async def test_a_bad_body_is_rejected_and_nothing_is_saved(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.post(lists_url(board.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert await count_lists(db_session) == 0


async def test_adding_a_list_needs_a_token(client: AsyncClient) -> None:
    response = await client.post(lists_url(uuid.uuid4()), json={"title": "To do"})

    assert response.status_code == 401


# --- GET /boards/{board_id}/lists (FR-BRD-05) ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_read_the_lists(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    await make_list(db_session, board, "To do")
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(lists_url(board.id), headers=auth(member))

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["To do"]


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_super_admin_and_an_auditor_can_read_the_lists_of_any_board(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    await make_list(db_session, board, "To do")
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(lists_url(board.id), headers=auth(reader))

    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_a_board_without_lists_gives_an_empty_array(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.get(lists_url(board.id), headers=auth(owner))

    assert response.status_code == 200
    assert response.json() == []


async def test_the_lists_come_in_order_of_position_and_only_from_this_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    other_board = await board_owned_by(db_session, owner, "Other board")
    # Saved out of order on purpose.
    await make_list(db_session, board, "Third", Decimal(3))
    await make_list(db_session, board, "First", Decimal(1))
    await make_list(db_session, board, "Between", Decimal("1.5"))
    await make_list(db_session, other_board, "Not mine", Decimal(2))

    response = await client.get(lists_url(board.id), headers=auth(owner))

    assert [item["title"] for item in response.json()] == ["First", "Between", "Third"]


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_reading_the_lists(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    await make_list(db_session, board, "Secret")
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.get(lists_url(board.id), headers=auth(stranger))

    assert response.status_code == 404
    assert "Secret" not in response.text


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_reading_the_lists_of_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    user = await make_user(db_session, system_group=system_group)

    response = await client.get(lists_url(uuid.uuid4()), headers=auth(user))

    assert response.status_code == 404


async def test_reading_the_lists_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(lists_url(uuid.uuid4()))

    assert response.status_code == 401


# --- PATCH /boards/{board_id}/lists/{list_id} (FR-LST-02) ---

# Who may rename a list: everyone who may add one. A Viewer is a member, so they get 403.
CAN_RENAME = CAN_CREATE


def list_url(board_id: uuid.UUID, list_id: uuid.UUID) -> str:
    return f"{lists_url(board_id)}/{list_id}"


@pytest.mark.parametrize("group_key", CAN_RENAME)
async def test_an_owner_an_admin_and_an_editor_can_rename_a_list(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board, "Old name", Decimal(7))
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "New name"}, headers=auth(member)
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(list_.id)
    assert response.json()["title"] == "New name"
    await db_session.refresh(list_)
    assert list_.title == "New name"
    # Renaming does not move the list.
    assert list_.position == Decimal(7)


async def test_a_super_admin_can_rename_any_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "By the Super Admin"}, headers=auth(admin)
    )

    assert response.status_code == 200


async def test_a_viewer_cannot_rename_a_list(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board, "Old name")
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "Hacked"}, headers=auth(viewer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    await db_session.refresh(list_)
    assert list_.title == "Old name"


async def test_an_auditor_cannot_rename_a_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board, "Old name")
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "Hacked"}, headers=auth(auditor)
    )

    assert response.status_code == 403
    await db_session.refresh(list_)
    assert list_.title == "Old name"


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_renaming_a_list(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board, "Old name")
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "Hacked"}, headers=auth(stranger)
    )

    assert response.status_code == 404
    await db_session.refresh(list_)
    assert list_.title == "Old name"


async def test_renaming_a_list_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.patch(
        list_url(board.id, uuid.uuid4()), json={"title": "Nothing"}, headers=auth(owner)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_an_editor_cannot_rename_a_list_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # The permission check only looks at the board in the URL. The list must belong to it.
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_list = await make_list(db_session, other_board, "Not yours")
    editor = await make_user(db_session, "editor")
    await give(db_session, editor, BOARD_EDITOR_GROUP_KEY, my_board)

    response = await client.patch(
        list_url(my_board.id, other_list.id), json={"title": "Hacked"}, headers=auth(editor)
    )

    assert response.status_code == 404
    await db_session.refresh(other_list)
    assert other_list.title == "Not yours"


async def test_spaces_around_the_new_title_are_removed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)

    response = await client.patch(
        list_url(board.id, list_.id), json={"title": "  Spaced  "}, headers=auth(owner)
    )

    assert response.json()["title"] == "Spaced"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": None},
        {"title": "x" * (LIST_TITLE_MAX_LENGTH + 1)},
        {"title": "Fine", "position": 1},
        {"title": "Fine", "board_id": str(uuid.uuid4())},
    ],
)
async def test_a_bad_rename_is_rejected_and_nothing_changes(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board, "Old name")

    response = await client.patch(list_url(board.id, list_.id), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    await db_session.refresh(list_)
    assert list_.title == "Old name"


async def test_an_id_that_is_not_a_uuid_is_a_validation_error_when_renaming(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.patch(
        f"{lists_url(board.id)}/not-a-uuid", json={"title": "x"}, headers=auth(owner)
    )

    assert response.status_code == 422


async def test_renaming_a_list_needs_a_token(client: AsyncClient) -> None:
    response = await client.patch(list_url(uuid.uuid4(), uuid.uuid4()), json={"title": "x"})

    assert response.status_code == 401


# --- DELETE /boards/{board_id}/lists/{list_id} (FR-LST-03) ---

# Who may delete a list: the Owner and the Admin. An Editor and a Viewer are members, so
# they get 403.
CAN_DELETE = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY]
CANNOT_DELETE = [BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]


@pytest.mark.parametrize("group_key", CAN_DELETE)
async def test_an_owner_and_an_admin_can_delete_a_list(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    list_id = list_.id
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.delete(list_url(board.id, list_id), headers=auth(member))

    assert response.status_code == 204
    assert response.content == b""
    db_session.expire_all()
    assert await db_session.get(List, list_id) is None


async def test_a_super_admin_can_delete_any_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    list_id = list_.id
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.delete(list_url(board.id, list_id), headers=auth(admin))

    assert response.status_code == 204
    db_session.expire_all()
    assert await db_session.get(List, list_id) is None


@pytest.mark.parametrize("group_key", CANNOT_DELETE)
async def test_an_editor_and_a_viewer_cannot_delete_a_list(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    list_id = list_.id
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.delete(list_url(board.id, list_id), headers=auth(member))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    db_session.expire_all()
    assert await db_session.get(List, list_id) is not None


async def test_an_auditor_cannot_delete_a_list(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    list_id = list_.id
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.delete(list_url(board.id, list_id), headers=auth(auditor))

    assert response.status_code == 403
    db_session.expire_all()
    assert await db_session.get(List, list_id) is not None


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_deleting_a_list(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    list_ = await make_list(db_session, board)
    list_id = list_.id
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.delete(list_url(board.id, list_id), headers=auth(stranger))

    assert response.status_code == 404
    db_session.expire_all()
    assert await db_session.get(List, list_id) is not None


async def test_deleting_a_list_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.delete(list_url(board.id, uuid.uuid4()), headers=auth(owner))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_an_admin_cannot_delete_a_list_of_another_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    my_board = await board_owned_by(db_session, owner, "My board")
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_list = await make_list(db_session, other_board, "Not yours")
    other_list_id = other_list.id
    admin = await make_user(db_session, "admin")
    await give(db_session, admin, BOARD_ADMIN_GROUP_KEY, my_board)

    response = await client.delete(list_url(my_board.id, other_list_id), headers=auth(admin))

    assert response.status_code == 404
    db_session.expire_all()
    assert await db_session.get(List, other_list_id) is not None


async def test_deleting_a_list_leaves_the_other_lists_alone(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    doomed = await make_list(db_session, board, "Doomed", Decimal(1))
    await make_list(db_session, board, "Kept", Decimal(2))

    response = await client.delete(list_url(board.id, doomed.id), headers=auth(owner))

    assert response.status_code == 204
    remaining = await client.get(lists_url(board.id), headers=auth(owner))
    assert [item["title"] for item in remaining.json()] == ["Kept"]


async def test_deleting_a_list_needs_a_token(client: AsyncClient) -> None:
    response = await client.delete(list_url(uuid.uuid4(), uuid.uuid4()))

    assert response.status_code == 401

"""Tests for the board endpoints (FR-BRD-01 to FR-BRD-05, FR-ADM-05).

Every built-in group is tried on every endpoint, as the Definition of Done asks.
"""

import uuid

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
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.permissions import PermissionKey
from app.core.redis import get_redis
from app.core.tokens import create_access_token
from app.models.board import BOARD_TITLE_MAX_LENGTH, Board
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories import permissions as permissions_repo
from app.repositories.permission_cache import get_cached
from app.repositories.users import create_user
from app.schemas.board import BOARD_DESCRIPTION_MAX_LENGTH
from app.services.permissions import get_user_permissions
from tests.helpers import make_board

pytestmark = pytest.mark.anyio

BOARDS_URL = "/api/v1/boards"

BOARD_GROUPS = [
    BOARD_OWNER_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
]

# What each built-in group may do, by group key.
PERMISSIONS_OF = {group.key: group.permissions for group in BUILTIN_GROUPS}


async def make_user(
    session: AsyncSession, name: str = "ada", system_group: str | None = USER_GROUP_KEY
) -> User:
    """A user with a system group (the User group, like every real account)."""
    user = await create_user(
        session, email=f"{name}@example.com", password_hash="x", display_name=name
    )
    if system_group is not None:
        await give(session, user, system_group)
    return user


async def give(
    session: AsyncSession, user: User, group_key: str, board: Board | None = None
) -> None:
    group = await permissions_repo.get_group_by_key(session, group_key)
    assert group is not None
    await permissions_repo.assign_group(
        session, user_id=user.id, group_id=group.id, board_id=board.id if board else None
    )


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def count(session: AsyncSession, model: type[Board] | type[UserGroupAssignment]) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def board_owned_by(session: AsyncSession, owner: User, title: str = "Roadmap") -> Board:
    """A board with its Owner assignment, like create_board makes."""
    board = await make_board(session, owner, title)
    await give(session, owner, BOARD_OWNER_GROUP_KEY, board)
    return board


# --- POST /boards (FR-BRD-01) ---


async def test_a_user_can_create_a_board_and_becomes_its_owner(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    response = await client.post(
        BOARDS_URL, json={"title": "Roadmap", "description": "Q1 plan"}, headers=auth(user)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Roadmap"
    assert body["description"] == "Q1 plan"
    assert body["owner_id"] == str(user.id)

    # The board is saved, and the creator holds the Owner group on it: both agree.
    board = await db_session.get(Board, uuid.UUID(body["id"]))
    assert board is not None
    assert board.owner_id == user.id
    owner_group = await permissions_repo.get_group_by_key(db_session, BOARD_OWNER_GROUP_KEY)
    assert owner_group is not None
    assignment = await db_session.scalar(
        select(UserGroupAssignment).where(UserGroupAssignment.board_id == board.id)
    )
    assert assignment is not None
    assert (assignment.user_id, assignment.group_id) == (user.id, owner_group.id)


async def test_the_new_board_can_be_opened_right_away(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    created = await client.post(BOARDS_URL, json={"title": "Roadmap"}, headers=auth(user))

    response = await client.get(f"{BOARDS_URL}/{created.json()['id']}", headers=auth(user))

    assert response.status_code == 200
    assert response.json()["title"] == "Roadmap"


async def test_the_description_is_optional(client: AsyncClient, db_session: AsyncSession) -> None:
    user = await make_user(db_session)

    response = await client.post(BOARDS_URL, json={"title": "Roadmap"}, headers=auth(user))

    assert response.status_code == 201
    assert response.json()["description"] is None


async def test_spaces_are_trimmed_and_an_empty_description_means_none(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    response = await client.post(
        BOARDS_URL, json={"title": "  Roadmap  ", "description": "   "}, headers=auth(user)
    )

    assert response.json()["title"] == "Roadmap"
    assert response.json()["description"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * (BOARD_TITLE_MAX_LENGTH + 1)},
        {"title": "Roadmap", "description": "x" * (BOARD_DESCRIPTION_MAX_LENGTH + 1)},
        {"title": "Roadmap", "owner_id": str(uuid.uuid4())},  # cannot be chosen by the client
        {"title": None},
    ],
)
async def test_a_bad_body_is_rejected_and_nothing_is_saved(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    user = await make_user(db_session)

    response = await client.post(BOARDS_URL, json=body, headers=auth(user))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert await count(db_session, Board) == 0


async def test_a_text_the_database_cannot_store_is_wrong_input_and_not_a_crash(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # PostgreSQL has no place for the invisible "zero" character.
    user = await make_user(db_session)

    response = await client.post(BOARDS_URL, json={"title": "Road\x00map"}, headers=auth(user))

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("validation_error", "Some fields are invalid.")
    assert error["request_id"] == response.headers["X-Request-ID"]


async def test_the_longest_allowed_title_and_description_work(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    body = {
        "title": "x" * BOARD_TITLE_MAX_LENGTH,
        "description": "y" * BOARD_DESCRIPTION_MAX_LENGTH,
    }

    response = await client.post(BOARDS_URL, json=body, headers=auth(user))

    assert response.status_code == 201


@pytest.mark.parametrize(
    ("system_group", "status_code"),
    [
        (USER_GROUP_KEY, 201),
        (SUPER_ADMIN_GROUP_KEY, 201),
        (AUDITOR_GROUP_KEY, 403),  # read-only (FR-ADM-05)
        (None, 403),  # no group at all
    ],
)
async def test_creating_a_board_needs_the_board_create_permission(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None, status_code: int
) -> None:
    user = await make_user(db_session, system_group=system_group)

    response = await client.post(BOARDS_URL, json={"title": "Roadmap"}, headers=auth(user))

    assert response.status_code == status_code
    expected_boards = 1 if status_code == 201 else 0
    assert await count(db_session, Board) == expected_boards


async def test_a_board_group_alone_does_not_allow_creating_boards(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member", system_group=None)
    await give(db_session, member, BOARD_EDITOR_GROUP_KEY, board)

    response = await client.post(BOARDS_URL, json={"title": "New"}, headers=auth(member))

    assert response.status_code == 403


async def test_creating_a_board_needs_a_token(client: AsyncClient) -> None:
    response = await client.post(BOARDS_URL, json={"title": "Roadmap"})

    assert response.status_code == 401


# --- GET /boards (FR-BRD-02) ---


async def test_the_dashboard_is_empty_for_a_new_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    response = await client.get(BOARDS_URL, headers=auth(user))

    assert response.status_code == 200
    assert response.json() == []


async def test_the_dashboard_shows_my_role_on_each_board_and_nobody_elses_boards(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    me = await make_user(db_session, "me")
    other = await make_user(db_session, "other")
    mine = await board_owned_by(db_session, me, "Mine")
    shared = await board_owned_by(db_session, other, "Shared with me")
    await give(db_session, me, BOARD_EDITOR_GROUP_KEY, shared)
    await board_owned_by(db_session, other, "Not mine")

    response = await client.get(BOARDS_URL, headers=auth(me))

    assert response.status_code == 200
    roles = {item["title"]: item["role"] for item in response.json()}
    assert roles == {"Mine": "owner", "Shared with me": "editor"}
    assert {item["id"] for item in response.json()} == {str(mine.id), str(shared.id)}


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_role_is_shown_on_the_dashboard(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(BOARDS_URL, headers=auth(member))

    assert [item["role"] for item in response.json()] == [group_key.removeprefix("board_")]


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_system_group_does_not_put_every_board_on_the_dashboard(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    await board_owned_by(db_session, owner)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(BOARDS_URL, headers=auth(reader))

    # They can open any board by its link, but the dashboard lists their own boards.
    assert response.json() == []


async def test_the_most_recently_changed_board_comes_first(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)
    older = await board_owned_by(db_session, user, "Older")
    newer = await board_owned_by(db_session, user, "Newer")
    # Inside one test transaction now() is the same for every row, so we set the times.
    older.updated_at = newer.updated_at.replace(year=newer.updated_at.year - 1)
    await db_session.flush()

    response = await client.get(BOARDS_URL, headers=auth(user))

    assert [item["title"] for item in response.json()] == ["Newer", "Older"]


async def test_the_dashboard_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(BOARDS_URL)

    assert response.status_code == 401


# --- GET /boards/{board_id} (FR-BRD-05) ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_read_the_board(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(member))

    assert response.status_code == 200
    assert response.json()["id"] == str(board.id)
    assert response.json()["title"] == "Roadmap"


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_super_admin_and_an_auditor_can_read_any_board(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(reader))

    assert response.status_code == 200


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_the_board_says_what_each_member_may_do(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    """The permissions of the board group, plus board.create from the User group."""
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(member))

    expected = PERMISSIONS_OF[group_key] | {PermissionKey.BOARD_CREATE}
    assert response.json()["permissions"] == sorted(expected)


@pytest.mark.parametrize("system_group", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_the_board_says_what_a_super_admin_and_an_auditor_may_do(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    reader = await make_user(db_session, "reader", system_group=system_group)

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(reader))

    assert response.json()["permissions"] == sorted(PERMISSIONS_OF[system_group])


async def test_the_permissions_are_for_this_board_only(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """The Owner of one board who is a Viewer on another one gets only the Viewer's rights there."""
    user = await make_user(db_session, "user")
    await board_owned_by(db_session, user, "Mine")
    other_board = await board_owned_by(db_session, await make_user(db_session, "owner"))
    await give(db_session, user, BOARD_VIEWER_GROUP_KEY, other_board)

    response = await client.get(f"{BOARDS_URL}/{other_board.id}", headers=auth(user))

    assert response.json()["permissions"] == ["board.create", "board.view"]


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_not_403(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(stranger))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_a_member_of_another_board_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    other_owner = await make_user(db_session, "other")
    await board_owned_by(db_session, other_owner, "Other board")

    response = await client.get(f"{BOARDS_URL}/{board.id}", headers=auth(other_owner))

    assert response.status_code == 404


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_board_that_does_not_exist_gets_404_for_everyone(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    # A Super Admin and an Auditor pass the permission check for any board ID, so the
    # service has to answer 404 itself. Everyone sees the same answer as for a hidden board.
    user = await make_user(db_session, system_group=system_group)

    response = await client.get(f"{BOARDS_URL}/{uuid.uuid4()}", headers=auth(user))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_an_id_that_is_not_a_uuid_is_a_validation_error(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    response = await client.get(f"{BOARDS_URL}/not-a-uuid", headers=auth(user))

    assert response.status_code == 422


async def test_reading_a_board_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(f"{BOARDS_URL}/{uuid.uuid4()}")

    assert response.status_code == 401


# --- PATCH /boards/{board_id} (FR-BRD-03) ---

# Who may edit a board: the Owner and the Admin. An Editor and a Viewer are members, so
# they get 403 (not 404).
CAN_EDIT = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY]
CANNOT_EDIT = [BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]


@pytest.mark.parametrize("group_key", CAN_EDIT)
async def test_an_owner_and_an_admin_can_edit_the_board(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}",
        json={"title": "New title", "description": "New description"},
        headers=auth(member),
    )

    assert response.status_code == 200
    assert response.json()["title"] == "New title"
    assert response.json()["description"] == "New description"
    await db_session.refresh(board)
    assert board.title == "New title"
    assert board.description == "New description"


async def test_a_super_admin_can_edit_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "By the Super Admin"}, headers=auth(admin)
    )

    assert response.status_code == 200
    assert response.json()["title"] == "By the Super Admin"


@pytest.mark.parametrize("group_key", CANNOT_EDIT)
async def test_an_editor_and_a_viewer_cannot_edit_the_board(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "Hacked"}, headers=auth(member)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    await db_session.refresh(board)
    assert board.title == "Roadmap"


async def test_an_auditor_cannot_edit_a_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "Hacked"}, headers=auth(auditor)
    )

    assert response.status_code == 403


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_editing(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "Hacked"}, headers=auth(stranger)
    )

    assert response.status_code == 404
    await db_session.refresh(board)
    assert board.title == "Roadmap"


async def test_editing_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.patch(
        f"{BOARDS_URL}/{uuid.uuid4()}", json={"title": "Nothing"}, headers=auth(admin)
    )

    assert response.status_code == 404


async def test_only_the_fields_that_are_sent_change(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    board.description = "Old description"
    await db_session.flush()

    only_title = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "Renamed"}, headers=auth(owner)
    )
    assert only_title.json()["title"] == "Renamed"
    assert only_title.json()["description"] == "Old description"

    only_description = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"description": "Changed"}, headers=auth(owner)
    )
    assert only_description.json()["title"] == "Renamed"
    assert only_description.json()["description"] == "Changed"


@pytest.mark.parametrize("empty", [None, "", "   "])
async def test_the_description_can_be_removed(
    client: AsyncClient, db_session: AsyncSession, empty: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    board.description = "Old description"
    await db_session.flush()

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"description": empty}, headers=auth(owner)
    )

    assert response.status_code == 200
    assert response.json()["description"] is None


async def test_spaces_around_the_new_title_are_removed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.patch(
        f"{BOARDS_URL}/{board.id}", json={"title": "  Spaced  "}, headers=auth(owner)
    )

    assert response.json()["title"] == "Spaced"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * (BOARD_TITLE_MAX_LENGTH + 1)},
        {"description": "x" * (BOARD_DESCRIPTION_MAX_LENGTH + 1)},
        {"owner_id": str(uuid.uuid4())},
        {"title": "Fine", "id": str(uuid.uuid4())},
    ],
)
async def test_a_bad_edit_is_rejected_and_nothing_changes(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, object]
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)

    response = await client.patch(f"{BOARDS_URL}/{board.id}", json=body, headers=auth(owner))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    await db_session.refresh(board)
    assert board.title == "Roadmap"
    assert board.owner_id == owner.id


async def test_editing_a_board_needs_a_token(client: AsyncClient) -> None:
    response = await client.patch(f"{BOARDS_URL}/{uuid.uuid4()}", json={"title": "x"})

    assert response.status_code == 401


# --- DELETE /boards/{board_id} (FR-BRD-04) ---


async def test_the_owner_can_delete_the_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    board_id = board.id
    headers = auth(owner)

    response = await client.delete(f"{BOARDS_URL}/{board_id}", headers=headers)

    assert response.status_code == 204
    assert response.content == b""
    db_session.expire_all()
    assert await db_session.get(Board, board_id) is None
    # The database removed the group assignments together with the board.
    assert await count(db_session, UserGroupAssignment) == 1  # only the User group is left
    follow_up = await client.get(f"{BOARDS_URL}/{board_id}", headers=headers)
    assert follow_up.status_code == 404


async def test_a_super_admin_can_delete_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    board_id = board.id
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.delete(f"{BOARDS_URL}/{board_id}", headers=auth(admin))

    assert response.status_code == 204
    db_session.expire_all()
    assert await db_session.get(Board, board_id) is None


@pytest.mark.parametrize(
    "group_key", [BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]
)
async def test_an_admin_an_editor_and_a_viewer_cannot_delete_the_board(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    board_id = board.id

    response = await client.delete(f"{BOARDS_URL}/{board_id}", headers=auth(member))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    db_session.expire_all()
    assert await db_session.get(Board, board_id) is not None


async def test_an_auditor_cannot_delete_a_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)

    response = await client.delete(f"{BOARDS_URL}/{board.id}", headers=auth(auditor))

    assert response.status_code == 403


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404_when_deleting(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    board_id = board.id

    response = await client.delete(f"{BOARDS_URL}/{board_id}", headers=auth(stranger))

    assert response.status_code == 404
    db_session.expire_all()
    assert await db_session.get(Board, board_id) is not None


async def test_deleting_a_board_that_does_not_exist_gets_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    response = await client.delete(f"{BOARDS_URL}/{uuid.uuid4()}", headers=auth(admin))

    assert response.status_code == 404


async def test_deleting_a_board_leaves_the_other_boards_alone(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    doomed = await board_owned_by(db_session, owner, "Doomed")
    kept = await board_owned_by(db_session, owner, "Kept")
    kept_id = kept.id

    response = await client.delete(f"{BOARDS_URL}/{doomed.id}", headers=auth(owner))

    assert response.status_code == 204
    dashboard = await client.get(BOARDS_URL, headers=auth(owner))
    assert [board["id"] for board in dashboard.json()] == [str(kept_id)]


async def test_deleting_a_board_clears_the_saved_permissions_of_its_members(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    member = await make_user(db_session, "member")
    await give(db_session, member, BOARD_EDITOR_GROUP_KEY, board)
    redis = get_redis()
    # Reading the board makes the API save what each member may do on it.
    await get_user_permissions(db_session, redis, member.id, board.id)
    await get_user_permissions(db_session, redis, owner.id, board.id)
    assert await get_cached(redis, member.id, board.id) is not None

    response = await client.delete(f"{BOARDS_URL}/{board.id}", headers=auth(owner))

    assert response.status_code == 204
    assert await get_cached(redis, member.id, board.id) is None
    assert await get_cached(redis, owner.id, board.id) is None


async def test_deleting_a_board_needs_a_token(client: AsyncClient) -> None:
    response = await client.delete(f"{BOARDS_URL}/{uuid.uuid4()}")

    assert response.status_code == 401

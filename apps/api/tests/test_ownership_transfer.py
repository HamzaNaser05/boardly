"""Tests for passing a board to a new Owner (FR-BRD-06, ADR 0013).

Who may do it is tested for every built-in group in test_manage_members_api.py. Here a Super
Admin removes or demotes the Owner.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from redis.asyncio.client import PubSub
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.errors import InvalidTokenError
from app.core.redis import get_redis
from app.models.board import Board
from app.models.card_assignee import CardAssignee
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.boards import get_board_and_stop_new_members
from app.services import invitations as invitations_service
from app.services import members as members_service
from tests.helpers import SavedBoard, make_assignee, make_card, make_list
from tests.test_accept_invitation_api import TOKEN, invite_guest
from tests.test_boards_api import auth, give, make_user
from tests.test_invitations_api import verified_user
from tests.test_manage_members_api import (
    OVERLAP_SECONDS,
    board,
    events,
    group_on,
    next_event,
    owner,
    url,
)

pytestmark = pytest.mark.anyio

# The fixtures of the other file, used here too.
__all__ = ["board", "events", "owner"]

LONG_AGO = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
async def root(db_session: AsyncSession) -> User:
    return await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)


async def join(
    session: AsyncSession, board: Board, name: str, group_key: str, day: int = 0
) -> User:
    """A member who joined the board on this day (a higher number is later)."""
    user = await make_user(session, name)
    await give(session, user, group_key, board)
    membership = await session.scalar(
        select(UserGroupAssignment).where(
            UserGroupAssignment.user_id == user.id, UserGroupAssignment.board_id == board.id
        )
    )
    assert membership is not None
    membership.created_at = LONG_AGO + timedelta(days=day)
    if day > 0:
        # Who joined later gets a lower ID. So if the date were ignored, the ID would always
        # choose the wrong person, and not only sometimes.
        membership.id = uuid.UUID(int=1000 - day)
    await session.flush()
    return user


async def check_only_owner(session: AsyncSession, board: Board, user: User) -> None:
    """Both places that store the Owner name this user, and nobody else is Owner."""
    await session.refresh(board)
    assert board.owner_id == user.id
    owner_ids = await session.scalars(
        select(UserGroupAssignment.user_id)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(
            UserGroupAssignment.board_id == board.id,
            PermissionGroup.key == BOARD_OWNER_GROUP_KEY,
        )
    )
    assert list(owner_ids) == [user.id]


# --- Who becomes the Owner ---


@pytest.mark.parametrize(
    ("members", "expected"),
    [
        pytest.param(
            [
                ("viewer", BOARD_VIEWER_GROUP_KEY, 1),
                ("editor", BOARD_EDITOR_GROUP_KEY, 2),
                ("admin", BOARD_ADMIN_GROUP_KEY, 3),
            ],
            "admin",
            id="an-admin-even-if-they-joined-last",
        ),
        pytest.param(
            [("viewer", BOARD_VIEWER_GROUP_KEY, 1), ("editor", BOARD_EDITOR_GROUP_KEY, 2)],
            "editor",
            id="then-an-editor",
        ),
        pytest.param([("viewer", BOARD_VIEWER_GROUP_KEY, 1)], "viewer", id="then-a-viewer"),
        pytest.param(
            [
                ("new", BOARD_ADMIN_GROUP_KEY, 9),
                ("oldest", BOARD_ADMIN_GROUP_KEY, 1),
                ("middle", BOARD_ADMIN_GROUP_KEY, 5),
            ],
            "oldest",
            id="the-longest-on-the-board-inside-a-role",
        ),
    ],
)
async def test_the_board_passes_to_the_right_member(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    root: User,
    members: list[tuple[str, str, int]],
    expected: str,
) -> None:
    users = {
        name: await join(db_session, board, name, group_key, day)
        for name, group_key, day in members
    }

    response = await client.delete(url(board, owner), headers=auth(root))

    assert response.status_code == 204
    await check_only_owner(db_session, board, users[expected])
    assert await group_on(db_session, board, owner) is None
    # The others keep their role.
    for name, group_key, _ in members:
        if name != expected:
            assert await group_on(db_session, board, users[name]) == group_key


async def test_a_deactivated_account_is_chosen_last(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, root: User
) -> None:
    inactive_admin = await join(db_session, board, "inactive", BOARD_ADMIN_GROUP_KEY, 1)
    inactive_admin.is_active = False
    viewer = await join(db_session, board, "viewer", BOARD_VIEWER_GROUP_KEY, 2)

    await client.delete(url(board, owner), headers=auth(root))
    await check_only_owner(db_session, board, viewer)

    # With only the deactivated account left, the board is still not deleted.
    await client.delete(url(board, viewer), headers=auth(root))
    await check_only_owner(db_session, board, inactive_admin)


# --- Removing the Owner ---


async def test_removing_the_owner_takes_effect_at_once_and_everyone_is_told(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    root: User,
    events: PubSub,
) -> None:
    editor = await join(db_session, board, "editor", BOARD_EDITOR_GROUP_KEY)
    card = await make_card(db_session, await make_list(db_session, board))
    await make_assignee(db_session, card, owner)
    board_url = f"/api/v1/boards/{board.id}"
    # These also save both users' permissions in Redis: the change must clear them.
    for user in (owner, editor):
        opened = await client.get(board_url, headers=auth(user))
        assert ("board.delete" in opened.json()["permissions"]) == (user is owner)

    await client.delete(url(board, owner), headers=auth(root))

    assert [await next_event(events) for _ in range(3)] == [
        ("member.role_changed", str(root.id), {"user_id": str(editor.id), "role": "owner"}),
        ("member.removed", str(root.id), {"user_id": str(owner.id)}),
        None,
    ]
    assert (await client.get(board_url, headers=auth(owner))).status_code == 404
    # In the tests all requests share one session, which still holds the old board.
    await db_session.refresh(board)
    opened = await client.get(board_url, headers=auth(editor))
    assert opened.json()["owner_id"] == str(editor.id)
    assert "board.delete" in opened.json()["permissions"]
    assert await db_session.scalar(select(CardAssignee.user_id)) is None


async def test_the_board_is_deleted_if_nobody_is_left(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    root: User,
    events: PubSub,
) -> None:
    board_id = board.id

    response = await client.delete(url(board, owner), headers=auth(root))

    assert response.status_code == 204
    assert await db_session.scalar(select(Board.id).where(Board.id == board_id)) is None
    assert await next_event(events) == ("board.deleted", str(root.id), {})
    assert await next_event(events) is None


async def test_only_this_board_changes_its_owner(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, root: User
) -> None:
    other = Board(owner_id=owner.id, title="Other")
    db_session.add(other)
    await db_session.flush()
    await give(db_session, owner, BOARD_OWNER_GROUP_KEY, other)
    await join(db_session, other, "member", BOARD_ADMIN_GROUP_KEY)
    editor = await join(db_session, board, "editor", BOARD_EDITOR_GROUP_KEY)

    await client.delete(url(board, owner), headers=auth(root))

    await check_only_owner(db_session, board, editor)
    await check_only_owner(db_session, other, owner)


# --- Demoting the Owner ---


@pytest.mark.parametrize(
    ("role", "group_key"), [("admin", BOARD_ADMIN_GROUP_KEY), ("viewer", BOARD_VIEWER_GROUP_KEY)]
)
async def test_a_demoted_owner_stays_with_the_new_role(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    root: User,
    events: PubSub,
    role: str,
    group_key: str,
) -> None:
    editor = await join(db_session, board, "editor", BOARD_EDITOR_GROUP_KEY)

    response = await client.patch(url(board, owner), json={"role": role}, headers=auth(root))

    assert response.status_code == 200
    assert response.json()["role"] == role
    # The board passes to somebody else, not back to the old Owner.
    await check_only_owner(db_session, board, editor)
    assert await group_on(db_session, board, owner) == group_key
    assert [await next_event(events) for _ in range(3)] == [
        ("member.role_changed", str(root.id), {"user_id": str(editor.id), "role": "owner"}),
        ("member.role_changed", str(root.id), {"user_id": str(owner.id), "role": role}),
        None,
    ]


async def test_an_owner_who_is_alone_cannot_be_demoted(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    root: User,
    events: PubSub,
) -> None:
    response = await client.patch(url(board, owner), json={"role": "admin"}, headers=auth(root))

    assert response.status_code == 409
    await check_only_owner(db_session, board, owner)
    assert await next_event(events) is None


# --- At the same moment (real, separate connections: see saved_board) ---


@pytest.fixture
async def saved_people(
    saved_board: SavedBoard, clean_redis: None
) -> AsyncIterator[dict[str, User]]:
    """Really committed: a Super Admin, an Admin and a Viewer of saved_board, and its Owner."""
    factory = get_session_factory()
    async with factory() as session:
        board = await session.get_one(Board, saved_board.board_id)
        owner = await session.get_one(User, board.owner_id)
        await give(session, owner, BOARD_OWNER_GROUP_KEY, board)
        root = await make_user(session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
        admin = await join(session, board, "admin", BOARD_ADMIN_GROUP_KEY)
        viewer = await join(session, board, "viewer", BOARD_VIEWER_GROUP_KEY)
        await session.commit()
    try:
        yield {"root": root, "admin": admin, "viewer": viewer, "owner": owner}
    finally:
        async with factory() as session:
            # The board first: a user who owns a board cannot be deleted.
            await session.execute(delete(Board).where(Board.id == saved_board.board_id))
            await session.execute(delete(User).where(User.id.in_([root.id, admin.id, viewer.id])))
            await session.commit()


async def remove(board_id: uuid.UUID, actor: User, user: User) -> None:
    async with get_session_factory()() as session:
        await members_service.remove_member(session, get_redis(), actor, board_id, user.id)


async def test_someone_who_is_leaving_does_not_become_the_owner(
    saved_board: SavedBoard, saved_people: dict[str, User]
) -> None:
    factory = get_session_factory()
    async with factory() as leaving:
        # The Admin is next in line, but is halfway through leaving: not committed yet.
        await leaving.execute(
            delete(UserGroupAssignment).where(
                UserGroupAssignment.user_id == saved_people["admin"].id,
                UserGroupAssignment.board_id == saved_board.board_id,
            )
        )
        removing = asyncio.create_task(
            remove(saved_board.board_id, saved_people["root"], saved_people["owner"])
        )
        await asyncio.sleep(OVERLAP_SECONDS)
        assert not removing.done()
        await leaving.commit()

    await removing
    async with factory() as session:
        board = await session.get_one(Board, saved_board.board_id)
        await check_only_owner(session, board, saved_people["viewer"])


async def test_someone_who_accepts_while_the_board_is_deleted_gets_a_clear_answer(
    saved_board: SavedBoard, saved_people: dict[str, User]
) -> None:
    factory = get_session_factory()
    async with factory() as session:
        guest = await verified_user(session, "guest")
        board = await session.get_one(Board, saved_board.board_id)
        await invite_guest(session, board)
        await session.commit()

    async def accept() -> None:
        async with factory() as session:
            await invitations_service.accept_invitation(session, get_redis(), guest, TOKEN)

    try:
        async with factory() as deleting:
            board_to_delete = await get_board_and_stop_new_members(deleting, saved_board.board_id)
            assert board_to_delete is not None
            accepting = asyncio.create_task(accept())
            await asyncio.sleep(OVERLAP_SECONDS)
            assert not accepting.done()
            # If accepting already held its invitation, both would now wait for each other.
            await deleting.delete(board_to_delete)
            await deleting.commit()

        with pytest.raises(InvalidTokenError):
            await accepting
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == guest.id))
            await session.commit()

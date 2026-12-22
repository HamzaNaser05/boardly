"""Tests for changing roles, removing members and leaving (FR-COL-08 to FR-COL-10, FR-ADM-05).

Every built-in group is tried on every endpoint, as the Definition of Done asks.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from redis.asyncio.client import PubSub
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.errors import ForbiddenError, NotFoundError
from app.core.redis import get_redis
from app.models.board import Board
from app.models.card_assignee import CardAssignee
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.members import get_membership_for_update
from app.schemas.board import BoardRole
from app.schemas.member import MemberUpdate
from app.services import cards as cards_service
from app.services import members as members_service
from app.services.boards import get_role_group
from app.services.events import board_channel
from tests.helpers import SavedBoard, make_assignee, make_card, make_list
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

# Long enough for a second request to reach the row that the first one holds.
OVERLAP_SECONDS = 0.3

SYSTEM_GROUPS = [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY]

# Written by hand from docs/permissions.md: (group, may manage Editors and Viewers, and Admins).
WHO_MAY_MANAGE = [
    (BOARD_OWNER_GROUP_KEY, True, True),
    (BOARD_ADMIN_GROUP_KEY, True, False),
    (BOARD_EDITOR_GROUP_KEY, False, False),
    (BOARD_VIEWER_GROUP_KEY, False, False),
    (SUPER_ADMIN_GROUP_KEY, True, True),
    (AUDITOR_GROUP_KEY, False, False),
]


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await make_user(db_session, "owner")


@pytest.fixture
async def board(db_session: AsyncSession, owner: User) -> Board:
    return await board_owned_by(db_session, owner)


@pytest.fixture
async def events(board: Board, client: AsyncClient) -> AsyncIterator[PubSub]:
    """Listens to the live events of the board."""
    async with get_redis().pubsub() as pubsub:
        await pubsub.subscribe(board_channel(board.id))
        # The first message only says that we are listening.
        assert await pubsub.get_message(timeout=5) is not None
        yield pubsub


async def next_event(events: PubSub) -> tuple[str, str, object] | None:
    """The key, the actor and the payload of the next event, or None if there is none."""
    message = await events.get_message(timeout=0.2)
    if message is None:
        return None
    event = json.loads(message["data"])
    return event["event"], event["actor_id"], event["payload"]


async def actor_with(session: AsyncSession, group_key: str, board: Board, owner: User) -> User:
    """Someone with this built-in group: the Owner, another member, or a system group."""
    if group_key == BOARD_OWNER_GROUP_KEY:
        return owner
    if group_key in SYSTEM_GROUPS:
        return await make_user(session, "actor", system_group=group_key)
    return await member_with(session, group_key, board, "actor")


async def member_with(
    session: AsyncSession, group_key: str, board: Board, name: str = "member"
) -> User:
    user = await make_user(session, name)
    await give(session, user, group_key, board)
    return user


def url(board: Board, user: User | uuid.UUID | str) -> str:
    return f"/api/v1/boards/{board.id}/members/{user.id if isinstance(user, User) else user}"


async def group_on(session: AsyncSession, board: Board, user: User) -> str | None:
    """The key of the user's group on the board, straight from the database."""
    return await session.scalar(
        select(PermissionGroup.key)
        .join(UserGroupAssignment, UserGroupAssignment.group_id == PermissionGroup.id)
        .where(UserGroupAssignment.user_id == user.id, UserGroupAssignment.board_id == board.id)
    )


# --- Changing a role (FR-COL-08) ---


@pytest.mark.parametrize(
    ("old_group", "new_role", "new_group"),
    [
        (BOARD_VIEWER_GROUP_KEY, "editor", BOARD_EDITOR_GROUP_KEY),
        (BOARD_EDITOR_GROUP_KEY, "viewer", BOARD_VIEWER_GROUP_KEY),
        (BOARD_EDITOR_GROUP_KEY, "admin", BOARD_ADMIN_GROUP_KEY),
        (BOARD_ADMIN_GROUP_KEY, "editor", BOARD_EDITOR_GROUP_KEY),
    ],
)
@pytest.mark.parametrize(("actor_group", "may_manage", "may_manage_admins"), WHO_MAY_MANAGE)
async def test_who_may_change_which_role(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    actor_group: str,
    may_manage: bool,
    may_manage_admins: bool,
    old_group: str,
    new_role: str,
    new_group: str,
) -> None:
    actor = await actor_with(db_session, actor_group, board, owner)
    member = await member_with(db_session, old_group, board)
    about_an_admin = BOARD_ADMIN_GROUP_KEY in (old_group, new_group)
    allowed = may_manage_admins if about_an_admin else may_manage

    response = await client.patch(url(board, member), json={"role": new_role}, headers=auth(actor))

    assert response.status_code == (200 if allowed else 403)
    if allowed:
        assert response.json() == {
            "id": str(member.id),
            "display_name": "member",
            "role": new_role,
        }
    assert await group_on(db_session, board, member) == (new_group if allowed else old_group)


async def test_a_new_role_works_at_once_and_everyone_is_told(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, events: PubSub
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)
    lists_url = f"/api/v1/boards/{board.id}/lists"
    # This also saves the Editor's permissions in Redis: the change must clear them.
    added = await client.post(lists_url, json={"title": "One"}, headers=auth(member))
    assert added.status_code == 201
    assert (await next_event(events) or [None])[0] == "list.created"

    await client.patch(url(board, member), json={"role": "viewer"}, headers=auth(owner))

    refused = await client.post(lists_url, json={"title": "Two"}, headers=auth(member))
    assert refused.status_code == 403
    assert await next_event(events) == (
        "member.role_changed",
        str(owner.id),
        {"user_id": str(member.id), "role": "viewer"},
    )


async def test_the_same_role_changes_nothing_and_sends_nothing(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, events: PubSub
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)

    response = await client.patch(url(board, member), json={"role": "editor"}, headers=auth(owner))

    assert response.status_code == 200
    assert response.json()["role"] == "editor"
    assert await next_event(events) is None


@pytest.mark.parametrize("body", [{}, {"role": "owner"}, {"role": "board_admin"}, {"position": 1}])
async def test_an_invalid_role_is_refused(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, body: dict[str, str]
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)

    response = await client.patch(url(board, member), json=body, headers=auth(owner))

    assert response.status_code == 422
    assert await group_on(db_session, board, member) == BOARD_EDITOR_GROUP_KEY


# --- Removing a member (FR-COL-08, FR-COL-09) ---


@pytest.mark.parametrize(
    "member_group", [BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]
)
@pytest.mark.parametrize(("actor_group", "may_manage", "may_manage_admins"), WHO_MAY_MANAGE)
async def test_who_may_remove_whom(
    client: AsyncClient,
    db_session: AsyncSession,
    board: Board,
    owner: User,
    actor_group: str,
    may_manage: bool,
    may_manage_admins: bool,
    member_group: str,
) -> None:
    actor = await actor_with(db_session, actor_group, board, owner)
    member = await member_with(db_session, member_group, board)
    allowed = may_manage_admins if member_group == BOARD_ADMIN_GROUP_KEY else may_manage

    response = await client.delete(url(board, member), headers=auth(actor))

    assert response.status_code == (204 if allowed else 403)
    assert await group_on(db_session, board, member) == (None if allowed else member_group)


async def test_a_removed_member_loses_access_at_once_and_everyone_is_told(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, events: PubSub
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)
    board_url = f"/api/v1/boards/{board.id}"
    # This also saves the member's permissions in Redis: removing them must clear them.
    assert (await client.get(board_url, headers=auth(member))).status_code == 200

    await client.delete(url(board, member), headers=auth(owner))

    assert (await client.get(board_url, headers=auth(member))).status_code == 404
    assert await next_event(events) == (
        "member.removed",
        str(owner.id),
        {"user_id": str(member.id)},
    )


async def test_a_removed_member_is_unassigned_on_this_board_only(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)
    other_board = await board_owned_by(db_session, owner, "Other")
    await give(db_session, member, BOARD_EDITOR_GROUP_KEY, other_board)
    list_ = await make_list(db_session, board)
    first, second = await make_card(db_session, list_), await make_card(db_session, list_)
    elsewhere = await make_card(db_session, await make_list(db_session, other_board))
    for card, user in [(first, member), (second, member), (elsewhere, member), (first, owner)]:
        await make_assignee(db_session, card, user)

    await client.delete(url(board, member), headers=auth(owner))

    rows = await db_session.execute(select(CardAssignee.card_id, CardAssignee.user_id))
    assert {tuple(row) for row in rows} == {(elsewhere.id, member.id), (first.id, owner.id)}
    assert await group_on(db_session, other_board, member) == BOARD_EDITOR_GROUP_KEY


# --- The Owner ---


@pytest.mark.parametrize(
    "actor_group", [group for group, _, _ in WHO_MAY_MANAGE if group != SUPER_ADMIN_GROUP_KEY]
)
async def test_only_a_super_admin_can_change_or_remove_the_owner(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User, actor_group: str
) -> None:
    # What a Super Admin can do is in test_ownership_transfer.py.
    actor = await actor_with(db_session, actor_group, board, owner)

    changed = await client.patch(url(board, owner), json={"role": "admin"}, headers=auth(actor))
    removed = await client.delete(url(board, owner), headers=auth(actor))

    assert (changed.status_code, removed.status_code) == (403, 403)
    assert await group_on(db_session, board, owner) == BOARD_OWNER_GROUP_KEY


# --- Leaving (FR-COL-10) ---


@pytest.mark.parametrize(
    "group_key", [BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY, BOARD_VIEWER_GROUP_KEY]
)
async def test_every_member_except_the_owner_can_leave(
    client: AsyncClient, db_session: AsyncSession, board: Board, events: PubSub, group_key: str
) -> None:
    member = await member_with(db_session, group_key, board)
    card = await make_card(db_session, await make_list(db_session, board))
    await make_assignee(db_session, card, member)

    response = await client.delete(url(board, "me"), headers=auth(member))

    assert response.status_code == 204
    assert await group_on(db_session, board, member) is None
    assert await db_session.scalar(select(CardAssignee.card_id)) is None
    assert await next_event(events) == (
        "member.removed",
        str(member.id),
        {"user_id": str(member.id)},
    )


async def test_the_owner_cannot_leave(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    response = await client.delete(url(board, "me"), headers=auth(owner))

    assert response.status_code == 403
    assert response.json()["error"]["message"] == "The Owner cannot leave the board."
    assert await group_on(db_session, board, owner) == BOARD_OWNER_GROUP_KEY


@pytest.mark.parametrize("system_group", SYSTEM_GROUPS)
async def test_someone_who_only_sees_the_board_has_nothing_to_leave(
    client: AsyncClient, db_session: AsyncSession, board: Board, system_group: str
) -> None:
    reader = await make_user(db_session, "reader", system_group=system_group)

    assert (await client.delete(url(board, "me"), headers=auth(reader))).status_code == 404


# --- Every endpoint: people who are not members, and missing tokens ---


async def test_someone_who_is_not_a_member_gets_the_same_404_as_nobody(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    # A member of another board only.
    stranger = await make_user(db_session, "stranger")
    await board_owned_by(db_session, stranger, "Other")
    messages = set()

    for target in (stranger.id, uuid.uuid4()):
        for response in (
            await client.patch(url(board, target), json={"role": "admin"}, headers=auth(owner)),
            await client.delete(url(board, target), headers=auth(owner)),
        ):
            assert response.status_code == 404
            messages.add(response.json()["error"]["message"])

    assert messages == {"This user is not a member of the board."}


async def call_all(
    client: AsyncClient, board: Board, target: User, headers: dict[str, str]
) -> set[int]:
    """The status codes of all three endpoints."""
    responses = [
        await client.patch(url(board, target), json={"role": "viewer"}, headers=headers),
        await client.delete(url(board, target), headers=headers),
        await client.delete(url(board, "me"), headers=headers),
    ]
    return {response.status_code for response in responses}


async def test_strangers_get_404_and_every_endpoint_needs_a_token(
    client: AsyncClient, db_session: AsyncSession, board: Board
) -> None:
    member = await member_with(db_session, BOARD_EDITOR_GROUP_KEY, board)
    stranger = await make_user(db_session, "stranger")

    assert await call_all(client, board, member, auth(stranger)) == {404}
    assert await call_all(client, board, member, {}) == {401}
    assert await group_on(db_session, board, member) == BOARD_EDITOR_GROUP_KEY


# --- At the same moment (real, separate connections: see saved_board) ---


@pytest.fixture
async def saved_member(saved_board: SavedBoard, clean_redis: None) -> AsyncIterator[User]:
    """A really committed Editor of saved_board. Deleted after the test."""
    factory = get_session_factory()
    async with factory() as session:
        board = await session.get_one(Board, saved_board.board_id)
        member = await member_with(session, BOARD_EDITOR_GROUP_KEY, board)
        await session.commit()
    try:
        yield member
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == member.id))
            await session.commit()


@pytest.fixture
async def saved_admin(saved_board: SavedBoard, clean_redis: None) -> AsyncIterator[User]:
    """A really committed Admin of saved_board. Deleted after the test."""
    factory = get_session_factory()
    async with factory() as session:
        board = await session.get_one(Board, saved_board.board_id)
        admin = await member_with(session, BOARD_ADMIN_GROUP_KEY, board, "admin")
        await session.commit()
    try:
        yield admin
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == admin.id))
            await session.commit()


async def test_someone_being_removed_cannot_be_assigned_to_a_card(
    saved_board: SavedBoard, saved_member: User
) -> None:
    factory = get_session_factory()

    async def assign_them() -> None:
        async with factory() as session:
            await cards_service.assign_user(
                session,
                get_redis(),
                saved_member,
                saved_board.board_id,
                saved_board.card_ids[0],
                saved_member.id,
            )

    async with factory() as removing:
        # The removal is halfway: the membership is deleted but not committed yet.
        await removing.execute(
            delete(UserGroupAssignment).where(
                UserGroupAssignment.user_id == saved_member.id,
                UserGroupAssignment.board_id == saved_board.board_id,
            )
        )
        assigning = asyncio.create_task(assign_them())
        await asyncio.sleep(OVERLAP_SECONDS)
        assert not assigning.done()
        await removing.commit()

    with pytest.raises(NotFoundError):
        await assigning
    async with factory() as session:
        assert await session.scalar(select(CardAssignee.card_id)) is None


async def test_an_admin_cannot_change_someone_who_becomes_admin_at_that_moment(
    saved_board: SavedBoard, saved_member: User, saved_admin: User
) -> None:
    factory = get_session_factory()

    async def admin_makes_them_viewer() -> None:
        async with factory() as session:
            await members_service.change_role(
                session,
                get_redis(),
                saved_admin,
                saved_board.board_id,
                saved_member.id,
                MemberUpdate(role=BoardRole.VIEWER),
            )

    async with factory() as owner_session:
        # The Owner is halfway: Editor to Admin, not committed yet.
        found = await get_membership_for_update(
            owner_session, board_id=saved_board.board_id, user_id=saved_member.id
        )
        assert found is not None
        found[0].group_id = (await get_role_group(owner_session, BoardRole.ADMIN)).id
        await owner_session.flush()

        second = asyncio.create_task(admin_makes_them_viewer())
        await asyncio.sleep(OVERLAP_SECONDS)
        assert not second.done()
        await owner_session.commit()

    # Without the lock, the second request would still have seen an Editor, and allowed it.
    with pytest.raises(ForbiddenError):
        await second
    async with factory() as session:
        board = await session.get_one(Board, saved_board.board_id)
        assert await group_on(session, board, saved_member) == BOARD_ADMIN_GROUP_KEY

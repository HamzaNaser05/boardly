"""Tests for the admin endpoints for accounts and their groups (FR-ADM-02, 04, 06, 07, 08)."""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.errors import ConflictError, ForbiddenError
from app.core.permissions import PermissionKey
from app.core.redis import get_redis
from app.models.activity_log import ActivityLog
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories import permissions as permissions_repo
from app.repositories.refresh_tokens import create_refresh_token
from app.routers.admin_users import SEARCH_MAX_LENGTH
from app.services import admin_users as admin_users_service
from app.services.activity import log_activity
from app.services.admin_users import USERS_PER_PAGE
from tests.test_admin_groups_api import GROUPS_URL, check_missing, create, log, user_with
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

USERS_URL = "/api/v1/admin/users"

# How long one request waits for the other in the test with two at the same moment.
OVERLAP_TIMEOUT_SECONDS = 0.5


@pytest.fixture
async def root(db_session: AsyncSession) -> User:
    return await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)


@pytest.fixture
async def ada(db_session: AsyncSession) -> User:
    return await make_user(db_session, "ada")


async def group_id(session: AsyncSession, key: str) -> uuid.UUID:
    group = await permissions_repo.get_group_by_key(session, key)
    assert group is not None
    return group.id


async def url_for(session: AsyncSession, user: User, group_key: str) -> str:
    """The URL to give this user a built-in group, or to take it away."""
    return f"{USERS_URL}/{user.id}/groups/{await group_id(session, group_key)}"


async def read(client: AsyncClient, actor: User, **params: str) -> dict[str, Any]:
    response = await client.get(USERS_URL, params=params, headers=auth(actor))
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def names(client: AsyncClient, actor: User, **params: str) -> list[str]:
    return [user["display_name"] for user in (await read(client, actor, **params))["users"]]


async def group_names(client: AsyncClient, actor: User, user: User) -> list[str]:
    users = (await read(client, actor))["users"]
    found = next(item for item in users if item["id"] == str(user.id))
    return [group["name"] for group in found["groups"]]


async def send(client: AsyncClient, actor: User, user_id: uuid.UUID, action: str) -> Response:
    """Rename, deactivate, activate or delete this account."""
    url = f"{USERS_URL}/{user_id}"
    if action == "rename":
        return await client.patch(url, json={"display_name": "New"}, headers=auth(actor))
    if action == "delete":
        return await client.delete(url, headers=auth(actor))
    return await client.post(f"{url}/{action}", headers=auth(actor))


async def change(client: AsyncClient, actor: User, user: User, action: str) -> int:
    return (await send(client, actor, user.id, action)).status_code


# --- Who may do what (every built-in group on every endpoint) ---


@pytest.mark.parametrize("group_key", [group.key for group in BUILTIN_GROUPS])
async def test_only_a_super_admin_changes_users_and_an_auditor_may_look(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User, group_key: str
) -> None:
    url = await url_for(db_session, ada, AUDITOR_GROUP_KEY)
    if group_key in BOARD_GROUPS:
        # A role on a board gives nothing on the admin pages, not even to an Owner.
        actor = await make_user(db_session, "actor")
        await give(db_session, actor, group_key, await board_owned_by(db_session, root))
    else:
        actor = await make_user(db_session, "actor", system_group=group_key)

    statuses = [
        (await client.get(USERS_URL, headers=auth(actor))).status_code,
        (await client.put(url, headers=auth(actor))).status_code,
        (await client.delete(url, headers=auth(actor))).status_code,
        await change(client, actor, ada, "rename"),
        await change(client, actor, ada, "deactivate"),
        await change(client, actor, ada, "activate"),
        await change(client, actor, ada, "delete"),
    ]

    expected = {
        SUPER_ADMIN_GROUP_KEY: [200, 204, 204, 200, 200, 200, 204],
        AUDITOR_GROUP_KEY: [200, 403, 403, 403, 403, 403, 403],
    }
    assert statuses == expected.get(group_key, [403] * 7)


async def test_every_endpoint_needs_a_log_in(client: AsyncClient) -> None:
    user = f"{USERS_URL}/{uuid.uuid4()}"
    url = f"{user}/groups/{uuid.uuid4()}"
    responses = [
        await client.get(USERS_URL),
        await client.put(url),
        await client.delete(url),
        await client.patch(user, json={"display_name": "New"}),
        await client.post(f"{user}/deactivate"),
        await client.post(f"{user}/activate"),
        await client.delete(user),
    ]
    assert [response.status_code for response in responses] == [401] * 7


# --- The list (FR-ADM-07) ---


async def test_what_the_list_shows(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    ada.is_verified = True
    ada.is_active = False
    # Her role on a board is not a system group, so it is not shown.
    await board_owned_by(db_session, ada)
    support = await create(client, root)
    await permissions_repo.assign_group(
        db_session, user_id=ada.id, group_id=uuid.UUID(support["id"])
    )
    await give(db_session, ada, AUDITOR_GROUP_KEY)

    [found] = (await read(client, root, search="ada"))["users"]

    # Exactly these fields: no password hash.
    assert found == {
        "id": str(ada.id),
        "email": "ada@example.com",
        "display_name": "ada",
        "is_verified": True,
        "is_active": False,
        "created_at": found["created_at"],
        "groups": [
            {
                "id": str(await group_id(db_session, AUDITOR_GROUP_KEY)),
                "name": "Auditor",
                "is_builtin": True,
            },
            {
                "id": str(await group_id(db_session, USER_GROUP_KEY)),
                "name": "User",
                "is_builtin": True,
            },
            {"id": support["id"], "name": "Support", "is_builtin": False},
        ],
    }


async def test_a_user_without_a_group_is_in_the_list(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    bob = await make_user(db_session, "bob", system_group=None)

    assert await group_names(client, root, bob) == []


async def test_the_list_loads_in_pages_newest_first(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    root.created_at = start - timedelta(days=1)
    for number in range(USERS_PER_PAGE + 1):
        user = await make_user(db_session, f"user{number}")
        # Two accounts share each moment, so the ID has to break the tie.
        user.created_at = start + timedelta(minutes=number // 2)
    await db_session.flush()

    first = await read(client, root)
    second = await read(client, root, before=first["users"][-1]["id"])

    assert (len(first["users"]), first["has_more"]) == (USERS_PER_PAGE, True)
    assert (len(second["users"]), second["has_more"]) == (2, False)
    users = first["users"] + second["users"]
    assert len({user["id"] for user in users}) == USERS_PER_PAGE + 2
    dates = [user["created_at"] for user in users]
    assert dates == sorted(dates, reverse=True)
    assert users[-1]["id"] == str(root.id)


async def test_a_full_last_page_has_no_more(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    for number in range(USERS_PER_PAGE - 1):
        await make_user(db_session, f"user{number}")

    page = await read(client, root)

    assert (len(page["users"]), page["has_more"]) == (USERS_PER_PAGE, False)


async def test_searching_in_names_and_emails(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    ada.display_name = "Countess Lovelace"
    bob = await make_user(db_session, "bob")
    bob.display_name = "100% Bob"
    await db_session.flush()

    assert await names(client, root, search="LOVE") == ["Countess Lovelace"]
    assert await names(client, root, search="ADA@example") == ["Countess Lovelace"]
    assert len(await names(client, root, search="example.com")) == 3
    # % and _ are normal characters, not "anything".
    assert await names(client, root, search="%") == ["100% Bob"]
    assert await names(client, root, search="_") == []
    assert len(await names(client, root, search="")) == 3


async def test_only_the_users_with_a_group(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    bob = await make_user(db_session, "bob", system_group=AUDITOR_GROUP_KEY)
    await make_user(db_session, "sara", system_group=AUDITOR_GROUP_KEY)
    # A role on a board is not a group for the whole app.
    board = await board_owned_by(db_session, ada)
    await give(db_session, bob, BOARD_VIEWER_GROUP_KEY, board)

    async def with_group(key: str, **params: str) -> set[str]:
        group = str(await group_id(db_session, key))
        return set(await names(client, root, group_id=group, **params))

    assert await with_group(SUPER_ADMIN_GROUP_KEY) == {"root"}
    assert await with_group(AUDITOR_GROUP_KEY) == {"bob", "sara"}
    # Together with the search.
    assert await with_group(AUDITOR_GROUP_KEY, search="SAR") == {"sara"}
    assert await with_group(AUDITOR_GROUP_KEY, search="ada") == set()
    assert await with_group(BOARD_VIEWER_GROUP_KEY) == set()
    assert await names(client, root, group_id=str(uuid.uuid4())) == []


async def test_the_users_with_a_group_load_in_pages(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    for number in range(USERS_PER_PAGE + 1):
        await make_user(db_session, f"auditor{number}", system_group=AUDITOR_GROUP_KEY)
        await make_user(db_session, f"user{number}")
    group = str(await group_id(db_session, AUDITOR_GROUP_KEY))

    first = await read(client, root, group_id=group)
    second = await read(client, root, group_id=group, before=first["users"][-1]["id"])

    assert (len(first["users"]), first["has_more"]) == (USERS_PER_PAGE, True)
    assert (len(second["users"]), second["has_more"]) == (1, False)
    found = {user["display_name"] for user in first["users"] + second["users"]}
    assert found == {f"auditor{number}" for number in range(USERS_PER_PAGE + 1)}


async def test_bad_list_parameters(client: AsyncClient, root: User) -> None:
    async def status_of(**params: str) -> int:
        return (await client.get(USERS_URL, params=params, headers=auth(root))).status_code

    assert await status_of(search="x" * (SEARCH_MAX_LENGTH + 1)) == 422
    assert await status_of(group_id="abc") == 422
    assert await status_of(before="abc") == 422
    assert await status_of(before=str(uuid.uuid4())) == 404


# --- Giving and taking away (FR-ADM-04, FR-ADM-08) ---


async def test_a_group_counts_at_once_and_is_logged(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    root_id = root.id
    url = await url_for(db_session, ada, AUDITOR_GROUP_KEY)
    payload = {
        "user_id": str(ada.id),
        "group_id": str(await group_id(db_session, AUDITOR_GROUP_KEY)),
    }
    await db_session.commit()

    async def ada_reads_the_groups() -> int:
        return (await client.get(GROUPS_URL, headers=auth(ada))).status_code

    # Each answer is saved in Redis, so every change has to clear it.
    assert await ada_reads_the_groups() == 403
    assert (await client.put(url, headers=auth(root))).status_code == 204
    assert await ada_reads_the_groups() == 200
    assert await group_names(client, root, ada) == ["Auditor", "User"]
    assignment = await db_session.scalar(
        select(UserGroupAssignment).where(UserGroupAssignment.granted_by == root_id)
    )
    assert assignment is not None
    assert (assignment.user_id, assignment.board_id) == (ada.id, None)

    assert (await client.delete(url, headers=auth(root))).status_code == 204
    assert await ada_reads_the_groups() == 403
    assert await group_names(client, root, ada) == ["User"]

    assert await log(db_session) == [("group.assigned", payload), ("group.unassigned", payload)]
    assert set(await db_session.scalars(select(ActivityLog.actor_id))) == {root_id}


async def test_the_saved_permissions_are_cleared_after_the_commit(
    client: AsyncClient,
    db_session: AsyncSession,
    root: User,
    ada: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Before the commit, another request could save the old permissions in Redis again."""
    url = await url_for(db_session, ada, AUDITOR_GROUP_KEY)
    auditor_id = await group_id(db_session, AUDITOR_GROUP_KEY)
    await db_session.commit()
    has_group: list[bool] = []

    async def look_at_the_database(_: object, user_id: uuid.UUID) -> None:
        # Undoes everything that is not committed yet.
        await db_session.rollback()
        has_group.append(
            await permissions_repo.has_system_group(
                db_session, user_id=user_id, group_id=auditor_id
            )
        )

    monkeypatch.setattr("app.services.admin_users.clear_user_permissions", look_at_the_database)
    await client.put(url, headers=auth(root))
    await client.delete(url, headers=auth(root))

    assert has_group == [True, False]


async def test_giving_a_group_twice_changes_nothing(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    url = await url_for(db_session, ada, AUDITOR_GROUP_KEY)

    statuses = [(await client.put(url, headers=auth(root))).status_code for _ in range(2)]

    assert statuses == [204, 204]
    assert len(await log(db_session)) == 1


async def test_what_does_not_exist(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    auditor = await group_id(db_session, AUDITOR_GROUP_KEY)
    nobody = f"{USERS_URL}/{uuid.uuid4()}/groups/{auditor}"
    no_group = f"{USERS_URL}/{ada.id}/groups/{uuid.uuid4()}"
    # A board group is given on a board, never here.
    board_group = await url_for(db_session, ada, BOARD_OWNER_GROUP_KEY)

    for url in (nobody, no_group, board_group):
        assert (await client.put(url, headers=auth(root))).status_code == 404
        assert (await client.delete(url, headers=auth(root))).status_code == 404
    # Ada does not have this group.
    not_given = await url_for(db_session, ada, AUDITOR_GROUP_KEY)
    assert (await client.delete(not_given, headers=auth(root))).status_code == 404
    assert await log(db_session) == []


async def test_a_role_on_a_board_stays(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    board = await board_owned_by(db_session, root)
    await give(db_session, ada, BOARD_VIEWER_GROUP_KEY, board)
    url = await url_for(db_session, ada, AUDITOR_GROUP_KEY)

    await client.put(url, headers=auth(root))
    await client.delete(url, headers=auth(root))

    assert await permissions_repo.is_board_member(db_session, user_id=ada.id, board_id=board.id)


# --- You can only give, or take away, what you have ---


async def test_a_group_manager_cannot_give_or_take_more_than_they_have(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    manager = await user_with(
        client, db_session, root, "manager", "group.assign", "user.view", "board.view"
    )
    support = await create(client, root)
    auditor = await url_for(db_session, ada, AUDITOR_GROUP_KEY)
    themselves = await url_for(db_session, manager, SUPER_ADMIN_GROUP_KEY)
    # Another Super Admin is left, so only this rule protects root.
    await give(db_session, ada, SUPER_ADMIN_GROUP_KEY)
    await give(db_session, ada, AUDITOR_GROUP_KEY)
    boss = await url_for(db_session, root, SUPER_ADMIN_GROUP_KEY)

    for response in (
        await client.put(auditor, headers=auth(manager)),
        await client.delete(auditor, headers=auth(manager)),
    ):
        check_missing(response, "group.view", "activity.read")
    assert (await client.put(themselves, headers=auth(manager))).status_code == 403
    assert (await client.delete(boss, headers=auth(manager))).status_code == 403

    # What they do have, they can give and take away.
    allowed = f"{USERS_URL}/{ada.id}/groups/{support['id']}"
    assert (await client.put(allowed, headers=auth(manager))).status_code == 204
    assert (await client.delete(allowed, headers=auth(manager))).status_code == 204
    assert await group_names(client, root, root) == ["Super Admin"]


# --- The User group and the last Super Admin (FR-ADM-06) ---


async def test_the_user_group_cannot_be_taken_away(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    url = await url_for(db_session, ada, USER_GROUP_KEY)

    response = await client.delete(url, headers=auth(root))

    assert response.status_code == 403
    assert await group_names(client, root, ada) == ["User"]


async def test_the_last_active_super_admin_stays(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    url = await url_for(db_session, root, SUPER_ADMIN_GROUP_KEY)
    alone = await client.delete(url, headers=auth(root))

    # A deactivated account cannot log in, so it does not count.
    await give(db_session, ada, SUPER_ADMIN_GROUP_KEY)
    ada.is_active = False
    await db_session.flush()
    with_inactive = await client.delete(url, headers=auth(root))

    assert [alone.status_code, with_inactive.status_code] == [409, 409]
    assert await group_names(client, root, root) == ["Super Admin"]

    ada.is_active = True
    await db_session.flush()
    # Now another one is left, so a Super Admin can even stop being one themselves.
    assert (await client.delete(url, headers=auth(root))).status_code == 204
    assert (await client.get(USERS_URL, headers=auth(root))).status_code == 403


@pytest.fixture
async def two_super_admins(test_database: None) -> AsyncIterator[list[User]]:
    """Two Super Admins, really committed, for a test with two real connections."""
    factory = get_session_factory()
    async with factory() as session:
        users = [
            await make_user(session, name, system_group=SUPER_ADMIN_GROUP_KEY)
            for name in ("first", "second")
        ]
        await session.commit()
    ids = [user.id for user in users]
    try:
        yield users
    finally:
        async with factory() as session:
            await session.execute(delete(ActivityLog).where(ActivityLog.actor_id.in_(ids)))
            await session.execute(delete(User).where(User.id.in_(ids)))
            await session.commit()


@pytest.mark.parametrize(
    "actions",
    [
        ("take", "take"),
        ("deactivate", "deactivate"),
        ("take", "deactivate"),
        ("delete", "delete"),
        ("delete", "take"),
    ],
)
async def test_two_super_admins_cannot_remove_each_other_at_the_same_moment(
    actions: tuple[str, str],
    two_super_admins: list[User],
    clean_redis: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = two_super_admins
    both_passed_the_checks = asyncio.Barrier(2)

    async def wait_for_the_other(*args: Any, **kwargs: Any) -> None:
        """Runs after the checks and before the commit: the worst moment to overlap.

        With the lock, the other request cannot get here, so we stop waiting and go on.
        """
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(both_passed_the_checks.wait(), OVERLAP_TIMEOUT_SECONDS)
        await log_activity(*args, **kwargs)

    monkeypatch.setattr("app.services.admin_users.log_activity", wait_for_the_other)

    async def remove(actor: User, target: User, action: str) -> None:
        async with get_session_factory()() as session:
            if action == "deactivate":
                await admin_users_service.deactivate_user(session, get_redis(), actor, target.id)
                return
            if action == "delete":
                await admin_users_service.delete_user(session, get_redis(), actor, target.id)
                return
            super_admin = await group_id(session, SUPER_ADMIN_GROUP_KEY)
            await admin_users_service.take_group(
                session, get_redis(), actor, target.id, super_admin
            )

    results = await asyncio.gather(
        remove(first, second, actions[0]),
        remove(second, first, actions[1]),
        return_exceptions=True,
    )

    # One worked. The other had to wait, and was then refused: because nobody else is left (409),
    # or because they are not a Super Admin themselves any more (403).
    refused = [result for result in results if result is not None]
    assert len(refused) == 1
    assert isinstance(refused[0], ConflictError | ForbiddenError)
    async with get_session_factory()() as session:
        active = await session.scalars(
            select(User.id)
            .join(UserGroupAssignment, UserGroupAssignment.user_id == User.id)
            .where(
                UserGroupAssignment.group_id == await group_id(session, SUPER_ADMIN_GROUP_KEY),
                User.is_active,
            )
        )
        assert len(active.all()) == 1


# --- Changing, deactivating and activating an account (FR-ADM-02) ---


async def test_renaming_a_user(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    ada_id = str(ada.id)

    responses = [await send(client, root, ada.id, "rename") for _ in range(2)]

    for response in responses:
        assert response.status_code == 200
        assert response.json()["display_name"] == "New"
        assert [group["name"] for group in response.json()["groups"]] == ["User"]
    # The second time nothing changed. The log says what changed, but no names.
    assert await log(db_session) == [
        ("user.updated", {"user_id": ada_id, "changed": ["display_name"]})
    ]
    assert (await db_session.get_one(User, uuid.UUID(ada_id))).display_name == "New"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"display_name": "  "},
        # With one of these, an admin could take over the account.
        {"display_name": "New", "email": "mine@example.com"},
        {"display_name": "New", "password": "a-new-password"},
        {"display_name": "New", "is_active": False},
    ],
)
async def test_only_the_name_can_change(
    client: AsyncClient, root: User, ada: User, body: dict[str, Any]
) -> None:
    response = await client.patch(f"{USERS_URL}/{ada.id}", json=body, headers=auth(root))

    assert response.status_code == 422


async def test_a_deactivated_user_is_out_until_activated(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    ada_id = ada.id
    now = datetime.now(UTC)
    for owner in (ada, root):
        await create_refresh_token(
            db_session,
            user_id=owner.id,
            token_hash=f"hash of {owner.display_name}",
            expires_at=now + timedelta(days=1),
        )
    board = await board_owned_by(db_session, ada)
    board_url = f"/api/v1/boards/{board.id}"
    await db_session.commit()

    async def ada_opens_her_board() -> int:
        return (await client.get(board_url, headers=auth(ada))).status_code

    assert await ada_opens_her_board() == 200

    response = await send(client, root, ada_id, "deactivate")

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert await ada_opens_her_board() == 403
    # Her saved log-ins are over, and nobody else's.
    revoked = await db_session.execute(
        select(RefreshToken.token_hash, RefreshToken.revoked_at.is_not(None)).order_by(
            RefreshToken.token_hash
        )
    )
    assert [tuple(row) for row in revoked] == [("hash of ada", True), ("hash of root", False)]

    response = await send(client, root, ada_id, "activate")

    assert response.json()["is_active"] is True
    # Nothing was lost: she still owns the board.
    assert await ada_opens_her_board() == 200
    assert await log(db_session) == [
        ("user.deactivated", {"user_id": str(ada_id)}),
        ("user.activated", {"user_id": str(ada_id)}),
    ]
    assert (await db_session.get_one(User, ada_id)).is_active is True


async def test_doing_it_twice_changes_and_logs_nothing(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    actions = ["activate", "deactivate", "deactivate", "activate", "activate"]

    assert [await change(client, root, ada, action) for action in actions] == [200] * 5

    assert [event for event, _ in await log(db_session)] == ["user.deactivated", "user.activated"]


async def test_nobody_can_deactivate_or_delete_themselves(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    # Another Super Admin is left, so only this rule says no.
    await give(db_session, ada, SUPER_ADMIN_GROUP_KEY)

    assert await change(client, root, root, "deactivate") == 403
    assert await change(client, root, root, "delete") == 403
    assert await change(client, ada, root, "deactivate") == 200


async def test_the_last_active_super_admin_cannot_be_deactivated_or_deleted(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    # Every permission, but not the Super Admin group: only then can somebody else try this.
    everything = [key.value for key in PermissionKey]
    strong = await user_with(client, db_session, root, "strong", *everything)

    assert await change(client, strong, root, "deactivate") == 409
    assert await change(client, strong, root, "delete") == 409
    assert await change(client, root, strong, "deactivate") == 200


@pytest.mark.parametrize("action", ["rename", "deactivate", "activate", "delete"])
async def test_nobody_can_change_a_user_with_more_permissions(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User, action: str
) -> None:
    # board.create too, because every account has the User group.
    manager = await user_with(client, db_session, root, "manager", "user.update", "user.delete")
    auditor = await make_user(db_session, "auditor", system_group=AUDITOR_GROUP_KEY)
    # Being the Owner of a board does not make somebody stronger here.
    await board_owned_by(db_session, ada)

    refused = await send(client, manager, auditor.id, action)

    check_missing(refused, "board.view", "user.view", "group.view", "activity.read")
    assert await change(client, manager, ada, action) == (204 if action == "delete" else 200)


@pytest.mark.parametrize("action", ["rename", "deactivate", "activate", "delete"])
async def test_changing_a_user_who_does_not_exist(
    client: AsyncClient, root: User, action: str
) -> None:
    assert (await send(client, root, uuid.uuid4(), action)).status_code == 404

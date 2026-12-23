"""Tests for the admin endpoints for permission groups (FR-ADM-03, FR-ADM-06, FR-ADM-08)."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.permissions import PermissionKey
from app.models.activity_log import ActivityLog
from app.models.permission_group import GROUP_NAME_MAX_LENGTH, PermissionGroup
from app.models.user import User
from app.repositories import permissions as permissions_repo
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

GROUPS_URL = "/api/v1/admin/groups"
PERMISSIONS_URL = "/api/v1/admin/permissions"
SUPPORT = {"name": "Support", "permissions": ["user.view", "board.view"]}


@pytest.fixture
async def root(db_session: AsyncSession) -> User:
    return await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)


async def create(client: AsyncClient, actor: User, **changes: Any) -> dict[str, Any]:
    """A custom group, made with the API."""
    response = await client.post(GROUPS_URL, json={**SUPPORT, **changes}, headers=auth(actor))
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def user_with(
    client: AsyncClient, session: AsyncSession, root: User, name: str, *permissions: str
) -> User:
    """A user with a custom group that has exactly these permissions."""
    group = await create(client, root, name=f"Group of {name}", permissions=list(permissions))
    user = await make_user(session, name)
    await permissions_repo.assign_group(session, user_id=user.id, group_id=uuid.UUID(group["id"]))
    return user


async def groups_by_name(client: AsyncClient, actor: User) -> dict[str, dict[str, Any]]:
    response = await client.get(GROUPS_URL, headers=auth(actor))
    assert response.status_code == 200
    return {group["name"]: group for group in response.json()}


async def log(session: AsyncSession) -> list[tuple[str, dict[str, Any]]]:
    """What was committed to the activity log, oldest first."""
    await session.rollback()
    rows = await session.scalars(select(ActivityLog).order_by(ActivityLog.created_at))
    found = list(rows)
    # Admin events belong to no board.
    assert all(row.board_id is None for row in found)
    return [(row.event.value, row.payload) for row in found]


# --- Who may do what (every built-in group on every endpoint) ---


@pytest.mark.parametrize("group_key", [group.key for group in BUILTIN_GROUPS])
async def test_only_a_super_admin_changes_groups_and_an_auditor_may_look(
    client: AsyncClient, db_session: AsyncSession, root: User, group_key: str
) -> None:
    url = f"{GROUPS_URL}/{(await create(client, root))['id']}"
    if group_key in BOARD_GROUPS:
        # A role on a board gives nothing on the admin pages, not even to an Owner.
        user = await make_user(db_session, "ada")
        await give(db_session, user, group_key, await board_owned_by(db_session, root))
    else:
        user = await make_user(db_session, "ada", system_group=group_key)
    headers = auth(user)

    statuses = [
        (await client.get(PERMISSIONS_URL, headers=headers)).status_code,
        (await client.get(GROUPS_URL, headers=headers)).status_code,
        (await client.post(GROUPS_URL, json={**SUPPORT, "name": "B"}, headers=headers)).status_code,
        (await client.patch(url, json={"name": "C"}, headers=headers)).status_code,
        (await client.delete(url, headers=headers)).status_code,
    ]

    expected = {
        SUPER_ADMIN_GROUP_KEY: [200, 200, 201, 200, 204],
        AUDITOR_GROUP_KEY: [200, 200, 403, 403, 403],
    }
    assert statuses == expected.get(group_key, [403] * 5)


async def test_every_endpoint_needs_a_log_in(client: AsyncClient) -> None:
    url = f"{GROUPS_URL}/{uuid.uuid4()}"
    responses = [
        await client.get(PERMISSIONS_URL),
        await client.get(GROUPS_URL),
        await client.post(GROUPS_URL, json=SUPPORT),
        await client.patch(url, json={"name": "C"}),
        await client.delete(url),
    ]
    assert [response.status_code for response in responses] == [401] * 5


# --- Reading ---


async def test_the_permissions_to_choose_from(client: AsyncClient, root: User) -> None:
    response = await client.get(PERMISSIONS_URL, headers=auth(root))

    assert [item["key"] for item in response.json()] == [key.value for key in PermissionKey]
    assert {"key": "card.delete", "description": "Delete cards"} in response.json()


async def test_the_list_has_every_group_with_its_permissions(
    client: AsyncClient, root: User
) -> None:
    custom = await create(client, root)

    response = await client.get(GROUPS_URL, headers=auth(root))

    groups = response.json()
    # System groups first, and custom ones after the built-in ones.
    assert [group["name"] for group in groups] == [
        "Auditor",
        "Super Admin",
        "User",
        "Support",
        "Admin",
        "Editor",
        "Owner",
        "Viewer",
    ]
    assert groups[3] == custom
    assert [group["is_builtin"] for group in groups].count(False) == 1
    for definition in BUILTIN_GROUPS:
        found = next(group for group in groups if group["name"] == definition.name)
        assert set(found["permissions"]) == set(definition.permissions)
        assert found["scope"] == definition.scope


# --- Creating ---


async def test_creating_a_group(client: AsyncClient, db_session: AsyncSession, root: User) -> None:
    root_id = root.id
    group = await create(client, root, name="  Support ")

    assert group == {
        "id": group["id"],
        "name": "Support",
        "scope": "system",
        "is_builtin": False,
        # In the order of the permission list, not the order that was sent.
        "permissions": ["board.view", "user.view"],
    }
    assert await log(db_session) == [
        (
            "group.created",
            {
                "group_id": group["id"],
                "name": "Support",
                "permissions": ["board.view", "user.view"],
            },
        )
    ]
    saved = await db_session.get_one(PermissionGroup, uuid.UUID(group["id"]))
    assert saved.created_by == root_id


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "  "},
        {"name": "x" * (GROUP_NAME_MAX_LENGTH + 1)},
        {"permissions": []},
        {"permissions": ["card.fly"]},
        {"is_builtin": True},
        {"scope": "board"},
        {"key": "super_admin"},
    ],
)
async def test_a_bad_body_is_refused(
    client: AsyncClient, db_session: AsyncSession, root: User, changes: dict[str, Any]
) -> None:
    response = await client.post(GROUPS_URL, json={**SUPPORT, **changes}, headers=auth(root))

    assert response.status_code == 422
    assert await log(db_session) == []


# --- Changing ---


async def test_renaming_and_changing_the_permissions(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    headers = auth(root)
    group = await create(client, root)
    url = f"{GROUPS_URL}/{group['id']}"

    renamed = await client.patch(url, json={"name": "Help desk"}, headers=headers)
    changed = await client.patch(
        url, json={"permissions": ["board.view", "card.delete"]}, headers=headers
    )

    assert renamed.json() == {**group, "name": "Help desk"}
    assert changed.json() == {**renamed.json(), "permissions": ["board.view", "card.delete"]}
    events = await log(db_session)
    listed = await client.get(GROUPS_URL, headers=headers)
    assert changed.json() in listed.json()
    assert events[1:] == [
        ("group.updated", {"group_id": group["id"], "changes": {"name": "Help desk"}}),
        (
            "group.updated",
            {
                "group_id": group["id"],
                "changes": {
                    "added_permissions": ["card.delete"],
                    "removed_permissions": ["user.view"],
                },
            },
        ),
    ]


async def test_sending_the_same_values_changes_and_logs_nothing(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    group = await create(client, root)

    response = await client.patch(f"{GROUPS_URL}/{group['id']}", json=SUPPORT, headers=auth(root))

    assert response.json() == group
    assert [event for event, _ in await log(db_session)] == ["group.created"]


@pytest.mark.parametrize("body", [{}, {"name": None}, {"permissions": None}, {"permissions": []}])
async def test_a_change_needs_a_value(client: AsyncClient, root: User, body: Any) -> None:
    group = await create(client, root)

    response = await client.patch(f"{GROUPS_URL}/{group['id']}", json=body, headers=auth(root))

    assert response.status_code == 422


async def test_new_permissions_count_at_once(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    ada = await user_with(client, db_session, root, "ada", "board.view")
    group_id = (await groups_by_name(client, root))["Group of ada"]["id"]

    async def set_permissions(*permissions: str) -> int:
        """Change the group, then say what Ada gets for the list of groups."""
        body = {"permissions": list(permissions)}
        response = await client.patch(f"{GROUPS_URL}/{group_id}", json=body, headers=auth(root))
        assert response.status_code == 200
        return (await client.get(GROUPS_URL, headers=auth(ada))).status_code

    # This saves "no permission" in Redis, so the change has to clear it.
    assert (await client.get(GROUPS_URL, headers=auth(ada))).status_code == 403
    assert await set_permissions("board.view", "group.view") == 200
    assert await set_permissions("board.view") == 403


async def test_the_saved_permissions_are_cleared_after_the_commit(
    client: AsyncClient, db_session: AsyncSession, root: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before the commit, another request could save the old permissions in Redis again."""
    group = await create(client, root)
    committed_name: list[str] = []

    async def look_at_the_database(session: AsyncSession, _: object, group_id: uuid.UUID) -> None:
        # Undoes everything that is not committed yet.
        await session.rollback()
        name = select(PermissionGroup.name).where(PermissionGroup.id == group_id)
        committed_name.append(await session.scalar(name) or "")

    monkeypatch.setattr("app.services.groups.clear_group_permissions", look_at_the_database)
    await client.patch(f"{GROUPS_URL}/{group['id']}", json={"name": "New"}, headers=auth(root))

    assert committed_name == ["New"]


# --- Names ---


@pytest.mark.parametrize("name", ["Support", "SUPPORT", "super admin", "Owner"])
async def test_two_groups_cannot_have_the_same_name(
    client: AsyncClient, root: User, name: str
) -> None:
    await create(client, root)
    other = await create(client, root, name="Other")

    created = await client.post(GROUPS_URL, json={**SUPPORT, "name": name}, headers=auth(root))
    renamed = await client.patch(
        f"{GROUPS_URL}/{other['id']}", json={"name": name}, headers=auth(root)
    )

    assert [created.status_code, renamed.status_code] == [409, 409]


async def test_a_group_can_change_the_capitals_of_its_own_name(
    client: AsyncClient, root: User
) -> None:
    group = await create(client, root)

    response = await client.patch(
        f"{GROUPS_URL}/{group['id']}", json={"name": "SUPPORT"}, headers=auth(root)
    )

    assert response.json()["name"] == "SUPPORT"


# --- You can only give what you have ---


def check_missing(response: Response, *permissions: str) -> None:
    assert response.status_code == 403
    error = response.json()["error"]
    assert error["code"] == "forbidden"
    assert error["details"] == {"missing_permissions": list(permissions)}


async def test_nobody_can_give_themselves_more_power(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    ada = await user_with(client, db_session, root, "ada", "group.view", "group.update")
    before = (await groups_by_name(client, root))["Group of ada"]

    response = await client.patch(
        f"{GROUPS_URL}/{before['id']}",
        json={"permissions": [*before["permissions"], "user.delete", "board.delete"]},
        headers=auth(ada),
    )

    check_missing(response, "board.delete", "user.delete")
    assert (await groups_by_name(client, root))["Group of ada"] == before


async def test_a_new_group_can_only_have_permissions_of_its_maker(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    ada = await user_with(client, db_session, root, "ada", "group.create", "board.view")
    # Being the Owner of a board does not count: the group would work on every board.
    await board_owned_by(db_session, ada)

    refused = await client.post(
        GROUPS_URL, json={"name": "X", "permissions": ["card.delete"]}, headers=auth(ada)
    )
    allowed = await client.post(
        GROUPS_URL, json={"name": "X", "permissions": ["board.view"]}, headers=auth(ada)
    )

    check_missing(refused, "card.delete")
    assert allowed.status_code == 201


async def test_renaming_and_taking_away_do_not_need_the_permissions(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    ada = await user_with(client, db_session, root, "ada", "group.update")
    strong = await create(client, root, permissions=["user.delete", "user.view"])

    response = await client.patch(
        f"{GROUPS_URL}/{strong['id']}",
        json={"name": "Weaker", "permissions": ["user.delete"]},
        headers=auth(ada),
    )

    assert response.status_code == 200
    assert response.json()["permissions"] == ["user.delete"]


# --- Built-in groups (FR-ADM-06) ---


@pytest.mark.parametrize("definition", BUILTIN_GROUPS, ids=lambda group: group.key)
async def test_a_built_in_group_cannot_be_changed_or_deleted(
    client: AsyncClient, db_session: AsyncSession, root: User, definition: Any
) -> None:
    headers = auth(root)
    before = (await groups_by_name(client, root))[definition.name]
    url = f"{GROUPS_URL}/{before['id']}"

    renamed = await client.patch(url, json={"name": "Boss"}, headers=headers)
    changed = await client.patch(url, json={"permissions": ["board.view"]}, headers=headers)
    deleted = await client.delete(url, headers=headers)

    assert [r.status_code for r in (renamed, changed, deleted)] == [403] * 3
    listed = await client.get(GROUPS_URL, headers=headers)
    assert before in listed.json()
    assert await log(db_session) == []


# --- Deleting ---


async def test_deleting_a_group(client: AsyncClient, db_session: AsyncSession, root: User) -> None:
    headers = auth(root)
    group = await create(client, root)

    response = await client.delete(f"{GROUPS_URL}/{group['id']}", headers=headers)

    assert response.status_code == 204
    assert (await log(db_session))[1:] == [
        ("group.deleted", {"group_id": group["id"], "name": "Support"})
    ]
    listed = await client.get(GROUPS_URL, headers=headers)
    assert group not in listed.json()


async def test_a_group_that_somebody_has_cannot_be_deleted(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    headers = auth(root)
    await user_with(client, db_session, root, "ada", "board.view")
    group = (await groups_by_name(client, root))["Group of ada"]
    await db_session.commit()

    response = await client.delete(f"{GROUPS_URL}/{group['id']}", headers=headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert [event for event, _ in await log(db_session)] == ["group.created"]
    listed = await client.get(GROUPS_URL, headers=headers)
    assert group in listed.json()


async def test_a_group_that_does_not_exist(client: AsyncClient, root: User) -> None:
    url = f"{GROUPS_URL}/{uuid.uuid4()}"

    changed = await client.patch(url, json={"name": "C"}, headers=auth(root))
    deleted = await client.delete(url, headers=auth(root))

    assert [changed.status_code, deleted.status_code] == [404, 404]

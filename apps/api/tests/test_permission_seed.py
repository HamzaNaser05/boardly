"""Tests for the permission keys, the built-in groups and the seed (FR-ADM-05, FR-ADM-06,
docs/permissions.md).

The test database is already seeded (see conftest.py). Tests that need an empty start delete
the rows inside their own transaction, which is rolled back at the end.
"""

import subprocess
import sys

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import BUILTIN_GROUPS, USER_GROUP_KEY
from app.core.permissions import PERMISSION_DESCRIPTIONS, PermissionKey
from app.models.permission import Permission
from app.models.permission_group import GroupScope, PermissionGroup, PermissionGroupPermission
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.users import create_user
from app.services.permission_seed import seed_permissions
from tests.alembic_runner import API_DIR

pytestmark = pytest.mark.anyio

# --- What docs/permissions.md says each group can do, written out by hand ---------------
# Not copied from the code, so a mistake in the code shows up as a failing test.

VIEWER = {"board.view"}
EDITOR = VIEWER | {
    "list.create",
    "list.update",
    "card.create",
    "card.update",
    "comment.create",
    "comment.update_own",
    "comment.delete_own",
}
ADMIN = EDITOR | {
    "board.update",
    "member.manage",
    "list.delete",
    "card.delete",
    "comment.delete_any",
}
OWNER = ADMIN | {"board.delete", "member.manage_admins"}
AUDITOR = {"board.view", "user.view", "group.view", "activity.read"}
USER = {"board.create"}
# Super Admin: every key.
ALL_KEYS = {key.value for key in PermissionKey}

EXPECTED = {
    "super_admin": ALL_KEYS,
    "auditor": AUDITOR,
    "user": USER,
    "board_owner": OWNER,
    "board_admin": ADMIN,
    "board_editor": EDITOR,
    "board_viewer": VIEWER,
}


async def permissions_of(session: AsyncSession, group_key: str) -> set[str]:
    rows = await session.scalars(
        select(Permission.key)
        .join(PermissionGroupPermission, PermissionGroupPermission.permission_id == Permission.id)
        .join(PermissionGroup, PermissionGroup.id == PermissionGroupPermission.group_id)
        .where(PermissionGroup.key == group_key)
    )
    return set(rows)


async def count(session: AsyncSession, table: type[object]) -> int:
    return await session.scalar(select(func.count()).select_from(table)) or 0


async def empty_tables(session: AsyncSession) -> None:
    """Remove the seeded rows (inside the test's transaction only)."""
    await session.execute(delete(PermissionGroup))
    await session.execute(delete(Permission))


# --- The keys in the code ---------------------------------------------------------------


def test_every_key_has_a_description_and_there_are_no_extra_ones() -> None:
    assert set(PERMISSION_DESCRIPTIONS) == set(PermissionKey)
    assert all(description.strip() for description in PERMISSION_DESCRIPTIONS.values())


def test_every_key_is_resource_dot_action_and_fits_the_column() -> None:
    for key in PermissionKey:
        resource, dot, action = key.value.partition(".")
        assert resource and dot and action, key
        assert len(key.value) <= 60, key


def test_the_built_in_groups_in_the_code_match_the_documented_table() -> None:
    in_code = {group.key: {key.value for key in group.permissions} for group in BUILTIN_GROUPS}

    assert in_code == EXPECTED


def test_there_are_three_system_groups_and_four_board_groups() -> None:
    scopes = {group.key: group.scope for group in BUILTIN_GROUPS}

    assert scopes == {
        "super_admin": GroupScope.SYSTEM,
        "auditor": GroupScope.SYSTEM,
        "user": GroupScope.SYSTEM,
        "board_owner": GroupScope.BOARD,
        "board_admin": GroupScope.BOARD,
        "board_editor": GroupScope.BOARD,
        "board_viewer": GroupScope.BOARD,
    }


def test_each_board_role_can_do_everything_the_one_below_it_can() -> None:
    assert VIEWER < EDITOR < ADMIN < OWNER


def test_the_auditor_can_only_read() -> None:
    # FR-ADM-05: every create, update and delete is rejected.
    writing = ("create", "update", "delete", "manage", "assign")
    for key in AUDITOR:
        assert not any(word in key for word in writing), key


# --- The seed ---------------------------------------------------------------------------


async def test_the_seed_creates_every_permission_and_the_seven_groups(
    db_session: AsyncSession,
) -> None:
    await empty_tables(db_session)

    await seed_permissions(db_session)

    assert await count(db_session, Permission) == len(PermissionKey)
    assert await count(db_session, PermissionGroup) == len(BUILTIN_GROUPS) == 7


@pytest.mark.parametrize("group_key", EXPECTED)
async def test_each_built_in_group_gets_exactly_its_permissions(
    db_session: AsyncSession, group_key: str
) -> None:
    await empty_tables(db_session)

    await seed_permissions(db_session)

    assert await permissions_of(db_session, group_key) == EXPECTED[group_key]


async def test_built_in_groups_are_marked_built_in_with_a_name_and_no_creator(
    db_session: AsyncSession,
) -> None:
    await seed_permissions(db_session)

    groups = (await db_session.scalars(select(PermissionGroup))).all()

    assert {group.key: group.name for group in groups} == {
        "super_admin": "Super Admin",
        "auditor": "Auditor",
        "user": "User",
        "board_owner": "Owner",
        "board_admin": "Admin",
        "board_editor": "Editor",
        "board_viewer": "Viewer",
    }
    assert all(group.is_builtin and group.created_by is None for group in groups)


async def test_running_the_seed_again_changes_nothing(db_session: AsyncSession) -> None:
    await empty_tables(db_session)
    await seed_permissions(db_session)
    groups_before = set(await db_session.scalars(select(PermissionGroup.id)))
    permissions_before = set(await db_session.scalars(select(Permission.id)))
    links_before = await count(db_session, PermissionGroupPermission)

    await seed_permissions(db_session)
    await seed_permissions(db_session)

    assert set(await db_session.scalars(select(PermissionGroup.id))) == groups_before
    assert set(await db_session.scalars(select(Permission.id))) == permissions_before
    assert await count(db_session, PermissionGroupPermission) == links_before


async def test_the_seed_puts_back_a_missing_permission_and_removes_an_extra_one(
    db_session: AsyncSession,
) -> None:
    await seed_permissions(db_session)
    viewer = await db_session.scalar(
        select(PermissionGroup).where(PermissionGroup.key == "board_viewer")
    )
    delete_card = await db_session.scalar(select(Permission).where(Permission.key == "card.delete"))
    view_board = await db_session.scalar(select(Permission).where(Permission.key == "board.view"))
    assert viewer is not None and delete_card is not None and view_board is not None
    # Someone changed the Viewer in the database: one permission too many, one missing.
    db_session.add(PermissionGroupPermission(group_id=viewer.id, permission_id=delete_card.id))
    await db_session.execute(
        delete(PermissionGroupPermission).where(
            PermissionGroupPermission.group_id == viewer.id,
            PermissionGroupPermission.permission_id == view_board.id,
        )
    )
    await db_session.flush()

    await seed_permissions(db_session)

    assert await permissions_of(db_session, "board_viewer") == VIEWER


async def test_the_seed_corrects_a_changed_description_and_name(db_session: AsyncSession) -> None:
    await seed_permissions(db_session)
    permission = await db_session.scalar(select(Permission).where(Permission.key == "card.delete"))
    group = await db_session.scalar(
        select(PermissionGroup).where(PermissionGroup.key == "board_editor")
    )
    assert permission is not None and group is not None
    permission.description = "old text"
    group.name = "Old name"
    await db_session.flush()

    await seed_permissions(db_session)
    await db_session.refresh(permission)
    await db_session.refresh(group)

    assert permission.description == PERMISSION_DESCRIPTIONS[PermissionKey.CARD_DELETE]
    assert group.name == "Editor"


async def test_the_seed_never_deletes_a_permission_or_touches_a_custom_group(
    db_session: AsyncSession,
) -> None:
    await seed_permissions(db_session)
    # A key that is no longer in the code, and a group made by a Super Admin.
    old_permission = Permission(key="old.removed_key", description="Not in the code any more")
    custom = PermissionGroup(key="night_shift", name="Night shift", scope=GroupScope.SYSTEM)
    db_session.add_all([old_permission, custom])
    await db_session.flush()
    db_session.add(PermissionGroupPermission(group_id=custom.id, permission_id=old_permission.id))
    await db_session.flush()

    await seed_permissions(db_session)

    assert await permissions_of(db_session, "night_shift") == {"old.removed_key"}
    await db_session.refresh(custom)
    assert custom.is_builtin is False


# --- Accounts made before the groups existed --------------------------------------------


async def make_user(session: AsyncSession, email: str) -> User:
    return await create_user(
        session, email=email, password_hash="not-a-real-hash", display_name="A"
    )


async def user_group_assignments(session: AsyncSession, user: User) -> list[tuple[str, object]]:
    rows = await session.execute(
        select(PermissionGroup.key, UserGroupAssignment.board_id)
        .join(UserGroupAssignment, UserGroupAssignment.group_id == PermissionGroup.id)
        .where(UserGroupAssignment.user_id == user.id)
    )
    return [(key, board_id) for key, board_id in rows]


async def test_the_seed_gives_the_user_group_to_accounts_that_lack_it(
    db_session: AsyncSession,
) -> None:
    old_account = await make_user(db_session, "old@example.com")

    await seed_permissions(db_session)

    assert await user_group_assignments(db_session, old_account) == [(USER_GROUP_KEY, None)]


async def test_running_the_seed_again_does_not_give_the_user_group_twice(
    db_session: AsyncSession,
) -> None:
    account = await make_user(db_session, "old@example.com")

    await seed_permissions(db_session)
    await seed_permissions(db_session)

    assert await user_group_assignments(db_session, account) == [(USER_GROUP_KEY, None)]


# --- The command ------------------------------------------------------------------------


def test_the_seed_command_runs_and_can_run_twice() -> None:
    # It inherits DATABASE_URL from conftest.py, so it works on the test database.
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-m", "scripts.seed"], cwd=API_DIR, capture_output=True, text=True
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert "up to date" in result.stdout

"""Database queries for permissions, groups and who has which group.

Like every repository, these functions never commit: the service decides when.
"""

import uuid

from sqlalchemy import ColumnElement, delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.permission import Permission
from app.models.permission_group import GroupScope, PermissionGroup, PermissionGroupPermission
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment


async def lock_permission_seed(session: AsyncSession, lock_id: int) -> None:
    """Wait until no other seed is running, and block the others until we commit.

    pg_advisory_xact_lock is a lock that we name with a number. PostgreSQL releases it by
    itself at the end of the transaction. Without it, two API containers starting at the
    same moment could both try to add the same group.
    """
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})


async def get_permissions_by_key(session: AsyncSession) -> dict[str, Permission]:
    """All permission rows, by key."""
    permissions = await session.scalars(select(Permission))
    return {permission.key: permission for permission in permissions}


async def add_permission(session: AsyncSession, *, key: str, description: str) -> Permission:
    """Add a permission row. flush() runs the INSERT now, so the row gets its id."""
    permission = Permission(key=key, description=description)
    session.add(permission)
    await session.flush()
    return permission


async def get_group_by_key(session: AsyncSession, key: str) -> PermissionGroup | None:
    """Return the group with this key (e.g. "user"), or None."""
    return await session.scalar(select(PermissionGroup).where(PermissionGroup.key == key))


async def add_builtin_group(
    session: AsyncSession, *, key: str, name: str, scope: GroupScope
) -> PermissionGroup:
    """Add a built-in group (one that cannot be deleted)."""
    group = PermissionGroup(key=key, name=name, scope=scope, is_builtin=True)
    session.add(group)
    await session.flush()
    return group


async def get_group_permission_ids(session: AsyncSession, group_id: uuid.UUID) -> set[uuid.UUID]:
    """The IDs of the permissions this group has."""
    rows = await session.scalars(
        select(PermissionGroupPermission.permission_id).where(
            PermissionGroupPermission.group_id == group_id
        )
    )
    return set(rows)


async def add_group_permissions(
    session: AsyncSession, group_id: uuid.UUID, permission_ids: set[uuid.UUID]
) -> None:
    session.add_all(
        PermissionGroupPermission(group_id=group_id, permission_id=permission_id)
        for permission_id in permission_ids
    )
    await session.flush()


async def remove_group_permissions(
    session: AsyncSession, group_id: uuid.UUID, permission_ids: set[uuid.UUID]
) -> None:
    await session.execute(
        delete(PermissionGroupPermission).where(
            PermissionGroupPermission.group_id == group_id,
            PermissionGroupPermission.permission_id.in_(permission_ids),
        )
    )


async def assign_group(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    group_id: uuid.UUID,
    board_id: uuid.UUID | None = None,
    granted_by: uuid.UUID | None = None,
) -> UserGroupAssignment:
    """Give a user a group. board_id None = a system group, which applies everywhere."""
    assignment = UserGroupAssignment(
        user_id=user_id, group_id=group_id, board_id=board_id, granted_by=granted_by
    )
    session.add(assignment)
    await session.flush()
    return assignment


async def assign_system_group_to_users_without_it(
    session: AsyncSession, group_id: uuid.UUID
) -> int:
    """Give this system group to every user who does not have it yet. Returns how many.

    Used for accounts made before the groups existed (M1).
    """
    has_it = select(UserGroupAssignment.user_id).where(
        UserGroupAssignment.group_id == group_id, UserGroupAssignment.board_id.is_(None)
    )
    user_ids = (await session.scalars(select(User.id).where(User.id.not_in(has_it)))).all()
    session.add_all(UserGroupAssignment(user_id=user_id, group_id=group_id) for user_id in user_ids)
    await session.flush()
    return len(user_ids)


async def has_system_group(
    session: AsyncSession, *, user_id: uuid.UUID, group_id: uuid.UUID
) -> bool:
    """Does this user hold this group system-wide (on no board)?"""
    found = await session.scalar(
        select(UserGroupAssignment.id).where(
            UserGroupAssignment.user_id == user_id,
            UserGroupAssignment.group_id == group_id,
            UserGroupAssignment.board_id.is_(None),
        )
    )
    return found is not None


async def remove_system_group(
    session: AsyncSession, *, user_id: uuid.UUID, group_id: uuid.UUID
) -> None:
    """Take a system group away from a user."""
    await session.execute(
        delete(UserGroupAssignment).where(
            UserGroupAssignment.user_id == user_id,
            UserGroupAssignment.group_id == group_id,
            UserGroupAssignment.board_id.is_(None),
        )
    )


async def has_other_active_holder(
    session: AsyncSession, *, group_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """Does somebody else, with an active account, hold this system group?"""
    found = await session.scalar(
        select(UserGroupAssignment.id)
        .join(User, User.id == UserGroupAssignment.user_id)
        .where(
            UserGroupAssignment.group_id == group_id,
            UserGroupAssignment.board_id.is_(None),
            UserGroupAssignment.user_id != user_id,
            User.is_active,
        )
        .limit(1)
    )
    return found is not None


async def get_system_groups_of_users(
    session: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[PermissionGroup]]:
    """The system groups of these users, in one query. Built-in groups first, then by name."""
    rows = await session.execute(
        select(UserGroupAssignment.user_id, PermissionGroup)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(UserGroupAssignment.user_id.in_(user_ids), UserGroupAssignment.board_id.is_(None))
        .order_by(PermissionGroup.is_builtin.desc(), PermissionGroup.name, PermissionGroup.id)
    )
    groups: dict[uuid.UUID, list[PermissionGroup]] = {user_id: [] for user_id in user_ids}
    for user_id, group in rows:
        groups[user_id].append(group)
    return groups


async def is_board_member(
    session: AsyncSession, *, user_id: uuid.UUID, board_id: uuid.UUID, keep: bool = False
) -> bool:
    """Does this user have a group on this board? A system group does not count.

    keep=True makes sure the answer stays true until this transaction ends: a request that
    removes the member waits. Other requests that only ask the same do not wait.
    """
    query = select(UserGroupAssignment.id).where(
        UserGroupAssignment.user_id == user_id, UserGroupAssignment.board_id == board_id
    )
    if keep:
        # FOR KEY SHARE: the weakest lock. It only stops the row from being deleted.
        query = query.with_for_update(read=True, key_share=True)
    return await session.scalar(query) is not None


async def get_permission_keys(
    session: AsyncSession, *, user_id: uuid.UUID, board_id: uuid.UUID | None
) -> set[str]:
    """Every permission key this user has, from all their groups, in one query.

    A system group (board_id empty) counts everywhere. A board group counts only on its
    own board, so it is only included when we ask about that board.
    """
    applies: ColumnElement[bool] = UserGroupAssignment.board_id.is_(None)
    if board_id is not None:
        applies = or_(applies, UserGroupAssignment.board_id == board_id)

    keys = await session.scalars(
        select(Permission.key)
        .distinct()
        .join(PermissionGroupPermission, PermissionGroupPermission.permission_id == Permission.id)
        .join(
            UserGroupAssignment, UserGroupAssignment.group_id == PermissionGroupPermission.group_id
        )
        .where(UserGroupAssignment.user_id == user_id, applies)
    )
    return set(keys)


async def get_user_ids_with_group(session: AsyncSession, group_id: uuid.UUID) -> list[uuid.UUID]:
    """Everyone who holds this group, on any board or system-wide."""
    user_ids = await session.scalars(
        select(UserGroupAssignment.user_id)
        .where(UserGroupAssignment.group_id == group_id)
        .distinct()
    )
    return list(user_ids)

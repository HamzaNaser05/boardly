"""Database queries for managing permission groups (FR-ADM-03).

Who has which group, and the permissions of a group, are in repositories/permissions.py.
Like every repository, these functions never commit: the service decides when.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.permission import Permission
from app.models.permission_group import GroupScope, PermissionGroup, PermissionGroupPermission


async def get_groups(session: AsyncSession) -> list[PermissionGroup]:
    """Every group: system groups first, built-in before custom, then by name."""
    groups = await session.scalars(
        select(PermissionGroup).order_by(
            PermissionGroup.scope,
            PermissionGroup.is_builtin.desc(),
            PermissionGroup.name,
            PermissionGroup.id,
        )
    )
    return list(groups)


async def get_permission_keys_by_group(session: AsyncSession) -> dict[uuid.UUID, set[str]]:
    """The permission keys of every group, in one query."""
    rows = await session.execute(
        select(PermissionGroupPermission.group_id, Permission.key).join(
            Permission, Permission.id == PermissionGroupPermission.permission_id
        )
    )
    keys: dict[uuid.UUID, set[str]] = {}
    for group_id, key in rows:
        keys.setdefault(group_id, set()).add(key)
    return keys


async def get_group_for_update(
    session: AsyncSession, group_id: uuid.UUID
) -> PermissionGroup | None:
    """Return the group and lock it, so two changes of one group take turns."""
    return await session.scalar(
        select(PermissionGroup).where(PermissionGroup.id == group_id).with_for_update()
    )


async def is_name_taken(
    session: AsyncSession, name: str, *, except_id: uuid.UUID | None = None
) -> bool:
    """Does another group have this name, in any upper/lower case?"""
    query = select(PermissionGroup.id).where(func.lower(PermissionGroup.name) == func.lower(name))
    if except_id is not None:
        query = query.where(PermissionGroup.id != except_id)
    return await session.scalar(query.limit(1)) is not None


async def add_custom_group(
    session: AsyncSession, *, name: str, created_by: uuid.UUID
) -> PermissionGroup:
    """Add a custom system group. flush() runs the INSERT now, so the group gets its id."""
    group = PermissionGroup(
        # Built-in groups are found by their key in the code. Nobody looks up a custom one that
        # way, but the column must be unique.
        key=f"custom_{uuid.uuid4().hex}",
        name=name,
        scope=GroupScope.SYSTEM,
        created_by=created_by,
    )
    session.add(group)
    await session.flush()
    return group


async def delete_group(session: AsyncSession, group: PermissionGroup) -> None:
    """Delete the group. Raises IntegrityError if somebody still has it."""
    await session.delete(group)
    await session.flush()

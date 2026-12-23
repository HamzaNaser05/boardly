"""Business rules for custom permission groups (FR-ADM-03, FR-ADM-06, FR-ADM-08).

A custom group is always a system group: its permissions count everywhere, on every board.
"""

import uuid
from collections.abc import Collection

from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.repositories import groups as groups_repo
from app.repositories import permissions as permissions_repo
from app.schemas.group import GroupCreate, GroupRead, GroupUpdate
from app.services.activity import log_activity
from app.services.permissions import clear_group_permissions, get_user_permissions

# The database rule that stops deleting a group somebody still has.
GROUP_IN_USE_CONSTRAINT = "fk_user_group_assignments_group_id_permission_groups"


async def get_groups(session: AsyncSession) -> list[GroupRead]:
    """Every group, built-in and custom, with its permissions."""
    groups = await groups_repo.get_groups(session)
    keys_by_group = await groups_repo.get_permission_keys_by_group(session)
    return [_to_read(group, keys_by_group.get(group.id, set())) for group in groups]


async def create_group(
    session: AsyncSession, redis: Redis, actor: User, data: GroupCreate
) -> GroupRead:
    """Create a custom system group (FR-ADM-03)."""
    await _check_actor_has(session, redis, actor, data.permissions)
    await _check_name_is_free(session, data.name)

    group = await groups_repo.add_custom_group(session, name=data.name, created_by=actor.id)
    await permissions_repo.add_group_permissions(
        session, group.id, await _permission_ids(session, data.permissions)
    )
    await log_activity(
        session,
        ActivityEvent.GROUP_CREATED,
        board_id=None,
        actor_id=actor.id,
        payload={
            "group_id": group.id,
            "name": group.name,
            "permissions": _in_order(data.permissions),
        },
    )
    await session.commit()
    return _to_read(group, data.permissions)


async def update_group(
    session: AsyncSession, redis: Redis, actor: User, group_id: uuid.UUID, data: GroupUpdate
) -> GroupRead:
    """Rename a custom group and/or replace its permissions (FR-ADM-03)."""
    group = await _get_custom_group(session, group_id)
    current = (await groups_repo.get_permission_keys_by_group(session)).get(group_id, set())
    wanted = current if data.permissions is None else {key.value for key in data.permissions}
    added = {PermissionKey(key) for key in wanted - current}
    removed = current - wanted

    # Only what is added: renaming, or taking a permission away, gives nobody more power.
    await _check_actor_has(session, redis, actor, added)

    changes: dict[str, object] = {}
    if data.name is not None and data.name != group.name:
        await _check_name_is_free(session, data.name, except_id=group_id)
        group.name = changes["name"] = data.name
    if added:
        await permissions_repo.add_group_permissions(
            session, group_id, await _permission_ids(session, added)
        )
        changes["added_permissions"] = _in_order(added)
    if removed:
        await permissions_repo.remove_group_permissions(
            session, group_id, await _permission_ids(session, removed)
        )
        changes["removed_permissions"] = sorted(removed)

    # The same name and permissions as before: nothing to save or to log.
    if changes:
        await log_activity(
            session,
            ActivityEvent.GROUP_UPDATED,
            board_id=None,
            actor_id=actor.id,
            payload={"group_id": group_id, "changes": changes},
        )
        await session.commit()
        # Everyone who has the group gets the new permissions at once (NFR-SEC-06).
        await clear_group_permissions(session, redis, group_id)
    return _to_read(group, wanted)


async def delete_group(session: AsyncSession, actor: User, group_id: uuid.UUID) -> None:
    """Delete a custom group that nobody has (FR-ADM-03).

    Nobody has it, so there are no saved permissions to forget in Redis.
    """
    group = await _get_custom_group(session, group_id)
    try:
        await groups_repo.delete_group(session, group)
    except IntegrityError as error:
        # The database checks this, so it is also right when somebody gets the group at this
        # very moment.
        await session.rollback()
        if GROUP_IN_USE_CONSTRAINT in str(error.orig):
            raise ConflictError(
                "Some users still have this group. Take it away from them first."
            ) from None
        raise
    await log_activity(
        session,
        ActivityEvent.GROUP_DELETED,
        board_id=None,
        actor_id=actor.id,
        payload={"group_id": group_id, "name": group.name},
    )
    await session.commit()


async def _get_custom_group(session: AsyncSession, group_id: uuid.UUID) -> PermissionGroup:
    """The group, locked. 404 if it does not exist, 403 if it is built-in (FR-ADM-06)."""
    group = await groups_repo.get_group_for_update(session, group_id)
    if group is None:
        raise NotFoundError("Group not found.")
    if group.is_builtin:
        raise ForbiddenError("Built-in groups cannot be changed or deleted.")
    return group


async def _check_actor_has(
    session: AsyncSession, redis: Redis, actor: User, permissions: Collection[PermissionKey]
) -> None:
    """You can only give what you have yourself.

    Otherwise someone with only `group.update` could add any permission to their own group, and
    so make themselves a Super Admin. Only system groups count here, like the group itself.
    """
    missing = set(permissions) - await get_user_permissions(session, redis, actor.id)
    if missing:
        raise ForbiddenError(
            "You can only give permissions that you have yourself.",
            details={"missing_permissions": _in_order(missing)},
        )


async def _check_name_is_free(
    session: AsyncSession, name: str, *, except_id: uuid.UUID | None = None
) -> None:
    """Two groups with one name, or a second "Super Admin", would be easy to mix up."""
    if await groups_repo.is_name_taken(session, name, except_id=except_id):
        raise ConflictError("There is already a group with this name.")


async def _permission_ids(session: AsyncSession, keys: Collection[str]) -> set[uuid.UUID]:
    rows = await permissions_repo.get_permissions_by_key(session)
    return {rows[key].id for key in keys}


def _in_order(keys: Collection[str]) -> list[PermissionKey]:
    """The keys in the order of the PermissionKey enum. A key the code does not know any more
    (the seed never deletes one) is left out."""
    return [key for key in PermissionKey if key.value in keys]


def _to_read(group: PermissionGroup, keys: Collection[str]) -> GroupRead:
    return GroupRead(
        id=group.id,
        name=group.name,
        scope=group.scope,
        is_builtin=group.is_builtin,
        permissions=_in_order(keys),
    )

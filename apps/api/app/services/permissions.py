"""What a user is allowed to do (NFR-SEC-05, NFR-SEC-06, docs/permissions.md).

`get_user_permissions` is the one question every permission check asks. The answer comes
from Redis if it is saved there, otherwise from PostgreSQL (and is then saved).

The "clear" functions must be called AFTER the database change is committed, whenever:
- a user gets or loses a group (clear_user_permissions), or
- a group gets or loses a permission (clear_group_permissions), or
- we do not know exactly what changed, like after the seed (clear_all_permissions).
Without that, a user would keep their old rights until the cache runs out.
"""

import uuid
from collections.abc import Collection

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError
from app.core.permissions import PermissionKey, in_order
from app.models.user import User
from app.repositories import permission_cache
from app.repositories import permissions as permissions_repo

_KNOWN_KEYS = {key.value for key in PermissionKey}


async def get_user_permissions(
    session: AsyncSession,
    redis: Redis,
    user_id: uuid.UUID,
    board_id: uuid.UUID | None = None,
) -> frozenset[PermissionKey]:
    """All the permissions this user has: their system groups, plus their group on this board.

    Without a board_id, only the system groups count (for example for admin pages).
    """
    keys = await permission_cache.get_cached(redis, user_id, board_id)
    if keys is None:
        found = await permissions_repo.get_permission_keys(
            session, user_id=user_id, board_id=board_id
        )
        await permission_cache.save(redis, user_id, board_id, found)
        keys = list(found)

    # A key that was removed from the code can still be in the table (the seed never
    # deletes rows). The code does not know it, so we leave it out.
    return frozenset(PermissionKey(key) for key in keys if key in _KNOWN_KEYS)


async def check_actor_has(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    permissions: Collection[PermissionKey],
    message: str = "You can only give or take away permissions that you have yourself.",
) -> None:
    """You can only give, or take away, what you have yourself. 403 otherwise.

    Without this, someone with only `group.update` could add any permission to their own group,
    and someone with only `group.assign` could make themselves a Super Admin, or take the Super
    Admin group from somebody else. Only system groups count here: a role on one board does not.
    """
    missing = set(permissions) - await get_user_permissions(session, redis, actor.id)
    if missing:
        raise ForbiddenError(
            message,
            details={"missing_permissions": in_order(missing)},
        )


async def clear_user_permissions(redis: Redis, user_id: uuid.UUID) -> None:
    """Forget what we saved for this user, on every board."""
    await permission_cache.delete_for_users(redis, [user_id])


async def clear_group_permissions(session: AsyncSession, redis: Redis, group_id: uuid.UUID) -> None:
    """A group's permissions changed: forget what we saved for everyone who has the group."""
    user_ids = await permissions_repo.get_user_ids_with_group(session, group_id)
    await permission_cache.delete_for_users(redis, user_ids)


async def clear_all_permissions(redis: Redis) -> None:
    """Forget everything we saved, for every user."""
    await permission_cache.delete_all(redis)

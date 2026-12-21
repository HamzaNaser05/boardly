"""The seed: copy the permission keys and the built-in groups from the code into the database.

It is safe to run again and again (idempotent): it adds what is missing, and fixes what
differs from the code. It runs when the API starts, and with `uv run python -m scripts.seed`.

The code is the source of truth for the built-in groups. A built-in group always ends up
with exactly the permissions listed in app/core/builtin_groups.py. Permission rows and groups
themselves are never deleted: a key that is removed from the code stays in the table, unused.
"""

import logging

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import BUILTIN_GROUPS, USER_GROUP_KEY
from app.core.permissions import PERMISSION_DESCRIPTIONS, PermissionKey
from app.repositories import permissions as permissions_repo
from app.services.permissions import clear_all_permissions

logger = logging.getLogger(__name__)

# The number we give PostgreSQL to name the seed lock. Any fixed number works, as long as
# nothing else in the app uses the same one.
SEED_LOCK_ID = 7_301_001


async def seed_permissions(session: AsyncSession) -> None:
    """Make the permissions and the built-in groups in the database match the code.

    Does not commit: the caller does, so the whole seed is saved together or not at all.
    """
    await permissions_repo.lock_permission_seed(session, SEED_LOCK_ID)

    # 1. The permissions: one row for every key in the enum.
    rows = await permissions_repo.get_permissions_by_key(session)
    for key in PermissionKey:
        description = PERMISSION_DESCRIPTIONS[key]
        if key.value not in rows:
            rows[key.value] = await permissions_repo.add_permission(
                session, key=key.value, description=description
            )
        elif rows[key.value].description != description:
            rows[key.value].description = description

    # 2. The seven groups, and which permissions each one has.
    for definition in BUILTIN_GROUPS:
        group = await permissions_repo.get_group_by_key(session, definition.key)
        if group is None:
            group = await permissions_repo.add_builtin_group(
                session, key=definition.key, name=definition.name, scope=definition.scope
            )
        else:
            group.name = definition.name
            group.is_builtin = True

        wanted = {rows[key.value].id for key in definition.permissions}
        current = await permissions_repo.get_group_permission_ids(session, group.id)
        await permissions_repo.add_group_permissions(session, group.id, wanted - current)
        await permissions_repo.remove_group_permissions(session, group.id, current - wanted)

    # 3. Accounts made before the groups existed get the User group too.
    user_group = await permissions_repo.get_group_by_key(session, USER_GROUP_KEY)
    assert user_group is not None  # We just made sure it exists.
    count = await permissions_repo.assign_system_group_to_users_without_it(session, user_group.id)
    if count:
        logger.info("Gave the User group to %d existing accounts.", count)


async def seed_and_commit(session: AsyncSession, redis: Redis) -> None:
    """Run the seed, save it, then forget the saved permissions of every user.

    The seed can change what a built-in group may do, or give the User group to old
    accounts, so what Redis remembers may be wrong now (NFR-SEC-06). We clear after the
    commit: before it, another request could save the old answer again.
    """
    await seed_permissions(session)
    await session.commit()
    await clear_all_permissions(redis)

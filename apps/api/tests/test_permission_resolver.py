"""Tests for working out what a user may do, and the Redis cache (NFR-SEC-05, NFR-SEC-06).

The two boards are saved by the autouse fixture below, only so that the IDs are real.
"""

import uuid

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.permissions import PermissionKey as P
from app.core.redis import get_redis
from app.models.user import User
from app.repositories import permission_cache
from app.repositories import permissions as permissions_repo
from app.repositories.users import create_user
from app.services.permission_seed import seed_and_commit
from app.services.permissions import (
    clear_all_permissions,
    clear_group_permissions,
    clear_user_permissions,
    get_user_permissions,
)
from tests.helpers import make_boards

pytestmark = pytest.mark.anyio

BOARD = uuid.uuid4()
OTHER_BOARD = uuid.uuid4()


@pytest.fixture(autouse=True)
async def boards(db_session: AsyncSession) -> None:
    await make_boards(db_session, BOARD, OTHER_BOARD)


@pytest.fixture
def redis(clean_redis: None) -> Redis:
    return get_redis()


async def make_user(session: AsyncSession, name: str = "ada") -> User:
    return await create_user(
        session, email=f"{name}@example.com", password_hash="x", display_name=name
    )


async def give(
    session: AsyncSession, user: User, group_key: str, board_id: uuid.UUID | None = None
) -> None:
    group = await permissions_repo.get_group_by_key(session, group_key)
    assert group is not None
    await permissions_repo.assign_group(
        session, user_id=user.id, group_id=group.id, board_id=board_id
    )


# --- Working out the permissions (database only the first time) ---


async def test_a_user_with_no_group_has_no_permissions(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)

    assert await get_user_permissions(db_session, redis, user.id) == frozenset()


async def test_the_user_group_can_only_create_boards(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)

    assert await get_user_permissions(db_session, redis, user.id) == {P.BOARD_CREATE}


async def test_a_super_admin_has_every_permission(db_session: AsyncSession, redis: Redis) -> None:
    user = await make_user(db_session)
    await give(db_session, user, SUPER_ADMIN_GROUP_KEY)

    assert await get_user_permissions(db_session, redis, user.id) == set(P)


async def test_an_auditor_can_only_read(db_session: AsyncSession, redis: Redis) -> None:
    user = await make_user(db_session)
    await give(db_session, user, AUDITOR_GROUP_KEY)

    expected = {P.BOARD_VIEW, P.USER_VIEW, P.GROUP_VIEW, P.ACTIVITY_READ}
    assert await get_user_permissions(db_session, redis, user.id) == expected
    # A system group counts on every board, so an Auditor can read any board.
    assert await get_user_permissions(db_session, redis, user.id, BOARD) == expected


async def test_a_board_group_only_counts_on_its_own_board(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, BOARD_VIEWER_GROUP_KEY, BOARD)

    assert await get_user_permissions(db_session, redis, user.id, BOARD) == {P.BOARD_VIEW}
    assert await get_user_permissions(db_session, redis, user.id, OTHER_BOARD) == frozenset()
    # Asking without a board looks at the system groups only.
    assert await get_user_permissions(db_session, redis, user.id) == frozenset()


async def test_system_and_board_groups_add_up(db_session: AsyncSession, redis: Redis) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)
    await give(db_session, user, BOARD_EDITOR_GROUP_KEY, BOARD)

    on_board = await get_user_permissions(db_session, redis, user.id, BOARD)

    assert P.BOARD_CREATE in on_board  # from the User group
    assert P.CARD_UPDATE in on_board  # from the Editor group
    assert P.CARD_DELETE not in on_board  # an Editor cannot delete cards
    assert P.BOARD_DELETE not in on_board


async def test_a_user_never_gets_the_permissions_of_someone_else(
    db_session: AsyncSession, redis: Redis
) -> None:
    ada = await make_user(db_session, "ada")
    bob = await make_user(db_session, "bob")
    await give(db_session, ada, SUPER_ADMIN_GROUP_KEY)

    assert await get_user_permissions(db_session, redis, bob.id) == frozenset()


async def test_a_key_that_is_not_in_the_code_any_more_is_ignored(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)
    # The seed never deletes permission rows, so an old key can stay in a group.
    group = await permissions_repo.get_group_by_key(db_session, USER_GROUP_KEY)
    assert group is not None
    old = await permissions_repo.add_permission(db_session, key="old.key", description="old")
    await permissions_repo.add_group_permissions(db_session, group.id, {old.id})

    assert await get_user_permissions(db_session, redis, user.id) == {P.BOARD_CREATE}


# --- The cache ---


async def test_the_answer_is_saved_in_redis_for_a_short_time(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)

    await get_user_permissions(db_session, redis, user.id)

    assert await permission_cache.get_cached(redis, user.id, None) == ["board.create"]
    time_left = await redis.ttl(f"{permission_cache.KEY_PREFIX}{user.id}")
    assert 0 < time_left <= permission_cache.CACHE_LIFETIME.total_seconds()


async def test_the_second_answer_comes_from_redis(db_session: AsyncSession, redis: Redis) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)
    await get_user_permissions(db_session, redis, user.id)

    # We change the database behind the cache's back: the cache still has the old answer.
    await give(db_session, user, SUPER_ADMIN_GROUP_KEY)

    assert await get_user_permissions(db_session, redis, user.id) == {P.BOARD_CREATE}


async def test_an_empty_answer_is_saved_too(db_session: AsyncSession, redis: Redis) -> None:
    user = await make_user(db_session)
    assert await get_user_permissions(db_session, redis, user.id) == frozenset()

    await give(db_session, user, SUPER_ADMIN_GROUP_KEY)

    # Still empty: "no permissions" was saved, it did not count as "nothing saved".
    assert await get_user_permissions(db_session, redis, user.id) == frozenset()


async def test_clearing_a_user_shows_their_new_groups_on_every_board(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, BOARD_VIEWER_GROUP_KEY, BOARD)
    await get_user_permissions(db_session, redis, user.id)
    await get_user_permissions(db_session, redis, user.id, BOARD)
    await give(db_session, user, SUPER_ADMIN_GROUP_KEY)

    await clear_user_permissions(redis, user.id)

    assert await get_user_permissions(db_session, redis, user.id) == set(P)
    assert await get_user_permissions(db_session, redis, user.id, BOARD) == set(P)


async def test_clearing_one_user_leaves_the_others_saved(
    db_session: AsyncSession, redis: Redis
) -> None:
    ada = await make_user(db_session, "ada")
    bob = await make_user(db_session, "bob")
    await get_user_permissions(db_session, redis, ada.id)
    await get_user_permissions(db_session, redis, bob.id)

    await clear_user_permissions(redis, ada.id)

    assert await permission_cache.get_cached(redis, ada.id, None) is None
    assert await permission_cache.get_cached(redis, bob.id, None) == []


async def test_clearing_a_group_updates_everyone_who_has_it(
    db_session: AsyncSession, redis: Redis
) -> None:
    holder = await make_user(db_session, "holder")
    other = await make_user(db_session, "other")
    await give(db_session, holder, USER_GROUP_KEY)
    await get_user_permissions(db_session, redis, holder.id)
    await get_user_permissions(db_session, redis, other.id)

    # The User group gets one more permission.
    group = await permissions_repo.get_group_by_key(db_session, USER_GROUP_KEY)
    assert group is not None
    rows = await permissions_repo.get_permissions_by_key(db_session)
    await permissions_repo.add_group_permissions(db_session, group.id, {rows[P.USER_VIEW.value].id})

    await clear_group_permissions(db_session, redis, group.id)

    assert await get_user_permissions(db_session, redis, holder.id) == {P.BOARD_CREATE, P.USER_VIEW}
    # Someone who does not have the group was not touched.
    assert await permission_cache.get_cached(redis, other.id, None) == []


async def test_clearing_everything_forgets_every_user(
    db_session: AsyncSession, redis: Redis
) -> None:
    ada = await make_user(db_session, "ada")
    bob = await make_user(db_session, "bob")
    await get_user_permissions(db_session, redis, ada.id)
    await get_user_permissions(db_session, redis, bob.id, BOARD)

    await clear_all_permissions(redis)

    assert await permission_cache.get_cached(redis, ada.id, None) is None
    assert await permission_cache.get_cached(redis, bob.id, BOARD) is None


async def test_the_seed_clears_the_saved_permissions(
    db_session: AsyncSession, redis: Redis
) -> None:
    user = await make_user(db_session)
    await give(db_session, user, USER_GROUP_KEY)
    await get_user_permissions(db_session, redis, user.id)

    # Someone removed a permission from the User group by hand. The seed puts it back.
    group = await permissions_repo.get_group_by_key(db_session, USER_GROUP_KEY)
    assert group is not None
    rows = await permissions_repo.get_permissions_by_key(db_session)
    await permissions_repo.remove_group_permissions(
        db_session, group.id, {rows[P.BOARD_CREATE.value].id}
    )
    await clear_group_permissions(db_session, redis, group.id)
    assert await get_user_permissions(db_session, redis, user.id) == frozenset()

    await seed_and_commit(db_session, redis)

    assert await permission_cache.get_cached(redis, user.id, None) is None
    assert await get_user_permissions(db_session, redis, user.id) == {P.BOARD_CREATE}

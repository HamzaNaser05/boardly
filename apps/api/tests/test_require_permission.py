"""Tests for require_permission and require_board_permission (NFR-SEC-05).

We build a small test app with one route per permission key, so the real API does not
change. Every built-in group is run against every key and the status is checked.

The expected results are written by hand from the tables in docs/permissions.md. They are
not copied from app/core/builtin_groups.py, so a mistake there cannot hide itself here.
The two boards are saved by the autouse fixture below, only so that the IDs are real.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_session
from app.core.dependencies import require_board_permission, require_permission
from app.core.errors import register_error_handlers
from app.core.middleware import request_context_middleware
from app.core.permissions import PermissionKey
from app.core.redis import get_redis
from app.core.tokens import create_access_token
from app.models.user import User
from app.repositories import permissions as permissions_repo
from app.repositories.users import create_user
from app.services.permissions import clear_user_permissions
from tests.helpers import make_boards

pytestmark = pytest.mark.anyio

BOARD = uuid.uuid4()
OTHER_BOARD = uuid.uuid4()

ALL_KEYS = {key.value for key in PermissionKey}

# --- What each group may do, from docs/permissions.md ---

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

BOARD_GROUPS = {
    BOARD_OWNER_GROUP_KEY: OWNER,
    BOARD_ADMIN_GROUP_KEY: ADMIN,
    BOARD_EDITOR_GROUP_KEY: EDITOR,
    BOARD_VIEWER_GROUP_KEY: VIEWER,
}
SYSTEM_GROUPS = {
    SUPER_ADMIN_GROUP_KEY: ALL_KEYS,
    AUDITOR_GROUP_KEY: AUDITOR,
    USER_GROUP_KEY: USER,
}


def build_test_app(session: AsyncSession) -> FastAPI:
    """An app with /system/<key> and /boards/{board_id}/<key> for every permission key."""
    test_app = FastAPI()
    register_error_handlers(test_app)
    test_app.add_middleware(BaseHTTPMiddleware, dispatch=request_context_middleware)

    async def ok() -> dict[str, bool]:
        return {"ok": True}

    for key in PermissionKey:
        test_app.add_api_route(
            f"/system/{key.value}", ok, dependencies=[Depends(require_permission(key))]
        )
        test_app.add_api_route(
            f"/boards/{{board_id}}/{key.value}",
            ok,
            dependencies=[Depends(require_board_permission(key))],
        )

    async def use_test_session() -> AsyncIterator[AsyncSession]:
        yield session

    test_app.dependency_overrides[get_session] = use_test_session
    return test_app


@pytest.fixture(autouse=True)
async def boards(db_session: AsyncSession) -> None:
    await make_boards(db_session, BOARD, OTHER_BOARD)


@pytest.fixture
async def http(db_session: AsyncSession, clean_redis: None) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=build_test_app(db_session))
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client


async def make_user(
    session: AsyncSession,
    *,
    system_group: str | None = None,
    board_group: str | None = None,
    board_id: uuid.UUID = BOARD,
) -> User:
    """A new user with an optional system group and an optional group on one board."""
    user = await create_user(
        session, email=f"{uuid.uuid4()}@example.com", password_hash="x", display_name="Test"
    )
    for group_key, group_board in ((system_group, None), (board_group, board_id)):
        if group_key is not None:
            group = await permissions_repo.get_group_by_key(session, group_key)
            assert group is not None
            await permissions_repo.assign_group(
                session, user_id=user.id, group_id=group.id, board_id=group_board
            )
    return user


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def statuses(http: AsyncClient, user: User, path: str) -> dict[str, int]:
    """The status code for every permission key. `path` has a {key} placeholder."""
    return {
        key: (await http.get(path.format(key=key), headers=auth(user))).status_code
        for key in sorted(ALL_KEYS)
    }


def expected(allowed: set[str]) -> dict[str, int]:
    """200 for the keys the group has, 403 for every other key."""
    return {key: 200 if key in allowed else 403 for key in sorted(ALL_KEYS)}


def hidden() -> dict[str, int]:
    """404 for every key: the user cannot even see the board."""
    return {key: 404 for key in sorted(ALL_KEYS)}


BOARD_PATH = f"/boards/{BOARD}/{{key}}"
SYSTEM_PATH = "/system/{key}"


# --- Board endpoints ---


@pytest.mark.parametrize("group_key", list(BOARD_GROUPS))
async def test_a_board_member_gets_what_their_board_group_allows(
    http: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    user = await make_user(db_session, system_group=USER_GROUP_KEY, board_group=group_key)

    # 200 for the group's keys (plus board.create from the User group), 403 for the rest:
    # they can see the board, but not do that.
    assert await statuses(http, user, BOARD_PATH) == expected(BOARD_GROUPS[group_key] | USER)


@pytest.mark.parametrize("group_key", list(SYSTEM_GROUPS))
async def test_a_system_group_counts_on_every_board(
    http: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    user = await make_user(db_session, system_group=group_key)

    result = await statuses(http, user, BOARD_PATH)

    if "board.view" in SYSTEM_GROUPS[group_key]:
        # Super Admin and Auditor can read any board.
        assert result == expected(SYSTEM_GROUPS[group_key])
    else:
        # The User group cannot read a board it is not a member of.
        assert result == hidden()


async def test_an_auditor_can_read_a_board_but_changes_nothing(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, system_group=AUDITOR_GROUP_KEY)
    write_keys = [key for key in ALL_KEYS if key not in AUDITOR]

    read = await http.get(BOARD_PATH.format(key="board.view"), headers=auth(user))
    writes = {
        (await http.get(BOARD_PATH.format(key=key), headers=auth(user))).status_code
        for key in write_keys
    }

    assert read.status_code == 200
    assert writes == {403}


async def test_a_user_with_no_group_gets_404_on_a_board(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    assert await statuses(http, user, BOARD_PATH) == hidden()


async def test_a_member_of_another_board_gets_404(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, board_group=BOARD_OWNER_GROUP_KEY, board_id=OTHER_BOARD)

    assert await statuses(http, user, BOARD_PATH) == hidden()


async def test_a_board_that_does_not_exist_looks_the_same_as_a_hidden_one(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, system_group=USER_GROUP_KEY)
    path = "/boards/{board}/board.view"

    hidden_board = await http.get(path.format(board=BOARD), headers=auth(user))
    missing_board = await http.get(path.format(board=uuid.uuid4()), headers=auth(user))

    assert hidden_board.status_code == missing_board.status_code == 404
    assert hidden_board.json()["error"]["code"] == missing_board.json()["error"]["code"]
    assert hidden_board.json()["error"]["message"] == missing_board.json()["error"]["message"]


async def test_the_403_and_404_use_our_error_format(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    viewer = await make_user(db_session, board_group=BOARD_VIEWER_GROUP_KEY)
    stranger = await make_user(db_session)

    forbidden = await http.get(BOARD_PATH.format(key="card.delete"), headers=auth(viewer))
    not_found = await http.get(BOARD_PATH.format(key="card.delete"), headers=auth(stranger))

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "not_found"


# --- System pages (admin pages): no board, system groups only ---


@pytest.mark.parametrize("group_key", list(SYSTEM_GROUPS))
async def test_a_system_page_gets_what_the_system_group_allows(
    http: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    user = await make_user(db_session, system_group=group_key)

    # 403 (never 404) for what is missing: admin pages are not secret.
    assert await statuses(http, user, SYSTEM_PATH) == expected(SYSTEM_GROUPS[group_key])


@pytest.mark.parametrize("group_key", list(BOARD_GROUPS))
async def test_a_board_group_gives_nothing_on_a_system_page(
    http: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    user = await make_user(db_session, board_group=group_key)

    assert await statuses(http, user, SYSTEM_PATH) == expected(set())


async def test_a_user_with_no_group_gets_403_on_a_system_page(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session)

    assert await statuses(http, user, SYSTEM_PATH) == expected(set())


# --- Not logged in ---


@pytest.mark.parametrize("path", ["/system/group.view", f"/boards/{BOARD}/board.view"])
async def test_without_a_token_the_answer_is_401(http: AsyncClient, path: str) -> None:
    response = await http.get(path)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize("path", ["/system/group.view", f"/boards/{BOARD}/board.view"])
async def test_with_a_bad_token_the_answer_is_401(http: AsyncClient, path: str) -> None:
    response = await http.get(path, headers={"Authorization": "Bearer not-a-real-token"})

    assert response.status_code == 401


# --- Changes take effect at once (NFR-SEC-06) ---


async def test_a_new_group_works_on_the_next_request(
    http: AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, system_group=USER_GROUP_KEY)
    path = BOARD_PATH.format(key="board.view")
    assert (await http.get(path, headers=auth(user))).status_code == 404

    viewer = await permissions_repo.get_group_by_key(db_session, BOARD_VIEWER_GROUP_KEY)
    assert viewer is not None
    await permissions_repo.assign_group(
        db_session, user_id=user.id, group_id=viewer.id, board_id=BOARD
    )
    await clear_user_permissions(get_redis(), user.id)

    assert (await http.get(path, headers=auth(user))).status_code == 200

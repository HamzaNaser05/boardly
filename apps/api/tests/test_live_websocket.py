"""Tests for the WebSocket that shows a board live (FR-RT-04, NFR-RT-03).

The events themselves are tested in test_live_events.py.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.events import ActivityEvent
from app.core.redis import get_redis
from app.core.tokens import ACCESS_TOKEN_LIFETIME, create_access_token
from app.main import app
from app.models.board import Board
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.routers import live
from app.schemas.event import BoardEvent
from app.services.events import board_channel
from app.services.permissions import clear_user_permissions
from tests.conftest import TEST_REDIS_DB
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user
from tests.websocket_client import WebSocketClient, open_websocket

pytestmark = pytest.mark.anyio

READY = {"type": "ready"}
PING = {"type": "ping"}
NOT_FOUND = (4404, "not_found")
UNAUTHORIZED = (4401, "unauthorized")


@pytest.fixture(autouse=True)
def use_test_session(client: AsyncClient, db_session: AsyncSession) -> None:
    """The WebSocket opens its own sessions: give it the one that is rolled back.

    The `client` fixture removes this again at the end.
    """

    @asynccontextmanager
    async def session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session_factory] = lambda: session


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await make_user(db_session, "owner")


@pytest.fixture
async def board(db_session: AsyncSession, owner: User) -> Board:
    return await board_owned_by(db_session, owner)


def ws_url(board_id: uuid.UUID) -> str:
    return f"/api/v1/boards/{board_id}/ws"


async def log_in(ws: WebSocketClient, user: User) -> None:
    assert await ws.next_message("websocket.accept")
    await ws.send({"token": create_access_token(user.id)})


async def rename(client: AsyncClient, board: Board, user: User, title: str) -> None:
    response = await client.patch(
        f"/api/v1/boards/{board.id}", json={"title": title}, headers=auth(user)
    )
    assert response.status_code == 200


async def count_listeners(board: Board) -> int:
    [(_, count)] = await get_redis().pubsub_numsub(board_channel(board.id))
    return int(count)


# --- Who can connect (every built-in group) ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_member_can_connect(
    db_session: AsyncSession, board: Board, group_key: str
) -> None:
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, member)
        assert await ws.receive() == READY


@pytest.mark.parametrize("group_key", [SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY])
async def test_a_system_group_that_reads_every_board_can_connect(
    db_session: AsyncSession, board: Board, group_key: str
) -> None:
    user = await make_user(db_session, "system", system_group=group_key)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, user)
        assert await ws.receive() == READY


async def test_a_non_member_gets_the_same_answer_as_for_no_board(
    db_session: AsyncSession, board: Board
) -> None:
    stranger = await make_user(db_session, "stranger", system_group=USER_GROUP_KEY)

    for board_id in (board.id, uuid.uuid4()):
        async with open_websocket(ws_url(board_id)) as ws:
            await log_in(ws, stranger)
            assert await ws.closed_with() == NOT_FOUND


async def test_a_super_admin_gets_404_for_a_board_that_does_not_exist(
    db_session: AsyncSession,
) -> None:
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)

    async with open_websocket(ws_url(uuid.uuid4())) as ws:
        await log_in(ws, admin)
        assert await ws.closed_with() == NOT_FOUND


@pytest.mark.parametrize("message", [{"token": "wrong"}, {"token": 5}, {}, "hello", None])
async def test_a_bad_first_message_is_refused(board: Board, message: object) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await ws.next_message("websocket.accept")
        await ws.send(message)
        assert await ws.closed_with() == UNAUTHORIZED


async def test_a_message_that_is_not_text_is_refused(board: Board) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await ws.next_message("websocket.accept")
        await ws.to_app.put({"type": "websocket.receive", "bytes": b"hello"})
        assert await ws.closed_with() == UNAUTHORIZED


async def test_an_expired_token_is_refused(board: Board, owner: User) -> None:
    long_ago = datetime.now(UTC) - ACCESS_TOKEN_LIFETIME - timedelta(minutes=1)

    async with open_websocket(ws_url(board.id)) as ws:
        await ws.next_message("websocket.accept")
        await ws.send({"token": create_access_token(owner.id, now=long_ago)})
        assert await ws.closed_with() == UNAUTHORIZED


async def test_a_browser_that_never_sends_a_token_is_disconnected(
    board: Board, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "LOGIN_TIMEOUT_SECONDS", 0.05)

    async with open_websocket(ws_url(board.id)) as ws:
        await ws.next_message("websocket.accept")
        assert await ws.closed_with() == UNAUTHORIZED


async def test_a_deactivated_account_is_refused(
    db_session: AsyncSession, board: Board, owner: User
) -> None:
    owner.is_active = False
    await db_session.flush()

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.closed_with() == (4403, "account_disabled")


# --- Receiving the events ---


async def test_everyone_viewing_the_board_gets_a_change(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    async with open_websocket(ws_url(board.id)) as first, open_websocket(ws_url(board.id)) as other:
        for ws, user in ((first, owner), (other, viewer)):
            await log_in(ws, user)
            assert await ws.receive() == READY

        await rename(client, board, owner, "New")

        for ws in (first, other):
            event = await ws.receive()
            assert event["event"] == "board.updated"
            assert event["actor_id"] == str(owner.id)
            assert event["payload"] == {"changes": {"title": "New"}}


async def test_events_arrive_in_order_and_only_for_this_board(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    other_board = await board_owned_by(db_session, owner, "Other")

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.receive() == READY

        await rename(client, board, owner, "One")
        await rename(client, other_board, owner, "Not for us")
        await rename(client, board, owner, "Two")

        titles = [(await ws.receive())["payload"]["changes"]["title"] for _ in range(2)]
        assert titles == ["One", "Two"]


async def test_what_the_browser_sends_later_is_ignored(
    client: AsyncClient, board: Board, owner: User
) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.receive() == READY

        await ws.send({"event": "board.deleted"})
        await rename(client, board, owner, "New")

        assert (await ws.receive())["event"] == "board.updated"


async def test_deleting_the_board_tells_the_viewers_and_closes(
    client: AsyncClient, board: Board, owner: User
) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.receive() == READY

        await client.delete(f"/api/v1/boards/{board.id}", headers=auth(owner))

        assert (await ws.receive())["event"] == "board.deleted"
        assert await ws.closed_with() == NOT_FOUND


# --- Ping, and losing access ---


async def test_a_quiet_connection_gets_pings(
    board: Board, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "PING_INTERVAL_SECONDS", 0.05)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert [await ws.receive() for _ in range(3)] == [READY, PING, PING]


async def test_the_ping_interval_is_the_one_we_promised() -> None:
    assert 25 <= live.PING_INTERVAL_SECONDS <= 30


async def remove_from_board(session: AsyncSession, user: User, board: Board) -> None:
    await session.execute(
        delete(UserGroupAssignment).where(
            UserGroupAssignment.user_id == user.id, UserGroupAssignment.board_id == board.id
        )
    )
    await clear_user_permissions(get_redis(), user.id)


async def test_a_removed_member_is_disconnected_at_the_next_check(
    db_session: AsyncSession, board: Board, monkeypatch: pytest.MonkeyPatch
) -> None:
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)
    monkeypatch.setattr(live, "PING_INTERVAL_SECONDS", 0.5)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, viewer)
        assert await ws.receive() == READY
        await remove_from_board(db_session, viewer, board)

        assert await ws.closed_with() == NOT_FOUND


async def test_a_removed_member_is_disconnected_at_once_and_the_others_are_told(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    # The normal ping interval, so only the event can cause this.
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)

    async with (
        open_websocket(ws_url(board.id)) as theirs,
        open_websocket(ws_url(board.id)) as others,
    ):
        for ws, user in ((theirs, viewer), (others, owner)):
            await log_in(ws, user)
            assert await ws.receive() == READY

        await client.delete(f"/api/v1/boards/{board.id}/members/{viewer.id}", headers=auth(owner))

        assert await theirs.closed_with() == NOT_FOUND
        assert (await others.receive())["event"] == "member.removed"
        # The others stay connected.
        await rename(client, board, owner, "Still here")
        assert (await others.receive())["event"] == "board.updated"


async def test_a_super_admin_who_is_removed_still_sees_the_board(
    client: AsyncClient, db_session: AsyncSession, board: Board, owner: User
) -> None:
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    await give(db_session, admin, BOARD_VIEWER_GROUP_KEY, board)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, admin)
        assert await ws.receive() == READY

        await client.delete(f"/api/v1/boards/{board.id}/members/{admin.id}", headers=auth(owner))
        await rename(client, board, owner, "New")

        assert [(await ws.receive())["event"] for _ in range(2)] == [
            "member.removed",
            "board.updated",
        ]


async def test_the_check_also_happens_on_a_busy_board(
    db_session: AsyncSession, board: Board, monkeypatch: pytest.MonkeyPatch
) -> None:
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, board)
    monkeypatch.setattr(live, "PING_INTERVAL_SECONDS", 0.2)
    event = BoardEvent(
        event=ActivityEvent.BOARD_UPDATED,
        board_id=board.id,
        actor_id=viewer.id,
        created_at=datetime.now(UTC),
        payload={},
    ).model_dump_json()

    async def always_an_event(*_: object, **__: object) -> str:
        await asyncio.sleep(0.001)
        return event

    monkeypatch.setattr(live, "next_event", always_an_event)

    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, viewer)
        assert await ws.receive() == READY
        await remove_from_board(db_session, viewer, board)

        async with asyncio.timeout(5):
            while (message := await ws.from_app.get())["type"] == "websocket.send":
                pass
        assert (message["type"], message["code"]) == ("websocket.close", 4404)


# --- Cleaning up ---


async def test_we_stop_listening_when_the_browser_leaves(board: Board, owner: User) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.receive() == READY
        assert await count_listeners(board) == 1

    assert await count_listeners(board) == 0


async def test_leaving_before_logging_in_is_fine(board: Board) -> None:
    async with open_websocket(ws_url(board.id)) as ws:
        await ws.next_message("websocket.accept")

    # open_websocket fails if the app crashed.
    assert ws.from_app.empty()


async def test_a_lost_redis_connection_closes_the_websocket(board: Board, owner: User) -> None:
    # Events may be missing now. The browser must know, so it can connect again and load the
    # board. (If a newer Redis library hides this by connecting again itself, this test fails.)
    async with open_websocket(ws_url(board.id)) as ws:
        await log_in(ws, owner)
        assert await ws.receive() == READY

        listeners = await get_redis().client_list(_type="pubsub")
        # Only ours: other programs, like the app you are running, use another database.
        [ours] = [item for item in listeners if item["db"] == str(TEST_REDIS_DB)]
        await get_redis().client_kill_filter(_id=ours["id"])

        assert (await ws.closed_with())[0] == 1011

"""Tests for what happens to somebody's things when their account is deleted (FR-ADM-02, FR-BRD-06).

Who may delete whom is in test_admin_users_api.py, with the other changes of an account. Who gets
a board is in test_ownership_transfer.py: the same function decides it here.
"""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from redis.asyncio.client import PubSub
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.database import get_session_factory
from app.core.events import ActivityEvent
from app.core.redis import get_redis
from app.models.activity_log import ActivityLog
from app.models.board import Board
from app.models.card import Card
from app.models.card_assignee import CardAssignee
from app.models.comment import Comment
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.refresh_tokens import create_refresh_token
from app.schemas.board import BoardCreate
from app.services import admin_users as admin_users_service
from app.services import boards as boards_service
from app.services.activity import log_activity
from app.services.events import board_channel
from tests.helpers import make_assignee, make_card, make_comment, make_list
from tests.test_admin_users_api import USERS_URL, two_super_admins
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

# The fixture of the other file, used here too.
__all__ = ["two_super_admins"]


@dataclass
class Scene:
    """Ada owns `shared` (with Bob and Cleo) and `alone`, and is a member of Bob's `other`.

    Only IDs: reading the log empties the objects.
    """

    root: uuid.UUID
    ada: uuid.UUID
    bob: uuid.UUID
    cleo: uuid.UUID
    shared: uuid.UUID
    alone: uuid.UUID
    other: uuid.UUID
    alone_card: uuid.UUID
    other_card: uuid.UUID
    comment: uuid.UUID
    root_headers: dict[str, str]
    ada_headers: dict[str, str]
    bob_headers: dict[str, str]


@pytest.fixture
async def scene(db_session: AsyncSession, client: AsyncClient) -> Scene:
    session = db_session
    root = await make_user(session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    ada, bob, cleo = [await make_user(session, name) for name in ("ada", "bob", "cleo")]
    shared = await board_owned_by(session, ada, "Shared")
    alone = await board_owned_by(session, ada, "Alone")
    other = await board_owned_by(session, bob, "Other")
    await give(session, cleo, BOARD_VIEWER_GROUP_KEY, shared)
    await give(session, bob, BOARD_ADMIN_GROUP_KEY, shared)
    await give(session, ada, BOARD_EDITOR_GROUP_KEY, other)
    alone_card = await make_card(session, await make_list(session, alone))
    other_card = await make_card(session, await make_list(session, other))
    await make_assignee(session, other_card, ada)
    await make_assignee(session, other_card, bob)
    comment = await make_comment(session, other_card.id, ada, "Please check this.")
    await create_refresh_token(
        session,
        user_id=ada.id,
        token_hash="hash",
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    # Something Ada did earlier.
    await log_activity(
        session,
        ActivityEvent.CARD_CREATED,
        board_id=other.id,
        actor_id=ada.id,
        payload={"title": "Old"},
    )
    await session.commit()
    return Scene(
        root.id, ada.id, bob.id, cleo.id, shared.id, alone.id, other.id,
        alone_card.id, other_card.id, comment.id, auth(root), auth(ada), auth(bob),
    )  # fmt: skip


@pytest.fixture
async def events(scene: Scene) -> AsyncIterator[PubSub]:
    """Listens to the live events of the three boards."""
    boards = (scene.shared, scene.alone, scene.other)
    async with get_redis().pubsub() as pubsub:
        await pubsub.subscribe(*[board_channel(board_id) for board_id in boards])
        for _ in boards:
            # These messages only say that we are listening.
            assert await pubsub.get_message(timeout=5) is not None
        yield pubsub


async def all_events(events: PubSub) -> list[tuple[uuid.UUID, str, dict[str, Any]]]:
    """The board, key and payload of every event until it is quiet."""
    found = []
    while (message := await events.get_message(timeout=0.2)) is not None:
        event = json.loads(message["data"])
        found.append((uuid.UUID(event["board_id"]), event["event"], event["payload"]))
    return found


async def rows(session: AsyncSession, query: Any) -> list[Any]:
    """What was committed. The rollback drops everything else."""
    await session.rollback()
    return list(await session.scalars(query))


async def delete_ada(client: AsyncClient, scene: Scene) -> int:
    response = await client.delete(f"{USERS_URL}/{scene.ada}", headers=scene.root_headers)
    return response.status_code


async def test_the_account_and_the_boards(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    assert await delete_ada(client, scene) == 204

    assert await rows(db_session, select(User.id).where(User.id == scene.ada)) == []
    assert await rows(db_session, select(RefreshToken)) == []
    ada_groups = select(UserGroupAssignment).where(UserGroupAssignment.user_id == scene.ada)
    assert await rows(db_session, ada_groups) == []

    # Bob, the Admin, got the shared board. Nobody else was on the other one, so it is gone.
    boards = await db_session.execute(select(Board.id, Board.owner_id))
    assert {board_id: owner_id for board_id, owner_id in boards} == {
        scene.shared: scene.bob,
        scene.other: scene.bob,
    }
    members = await client.get(f"/api/v1/boards/{scene.shared}/members", headers=scene.bob_headers)
    assert [(m["display_name"], m["role"]) for m in members.json()] == [
        ("bob", "owner"),
        ("cleo", "viewer"),
    ]
    assert await rows(db_session, select(Card.id)) == [scene.other_card]


async def test_their_work_stays_without_their_name(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    await delete_ada(client, scene)

    assert await rows(db_session, select(CardAssignee.user_id)) == [scene.bob]
    [comment] = await rows(db_session, select(Comment))
    assert (comment.id, comment.author_id, comment.body) == (
        scene.comment,
        None,
        "Please check this.",
    )
    url = f"/api/v1/boards/{scene.other}/cards/{scene.other_card}/comments"
    answer = await client.get(url, headers=scene.bob_headers)
    assert answer.json()["comments"][0]["author"] is None


async def test_what_the_log_says(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    await delete_ada(client, scene)

    log = await rows(db_session, select(ActivityLog).order_by(ActivityLog.created_at))
    assert (log[0].event, log[0].actor_id) == ("card.created", None)
    assert {row.actor_id for row in log[1:]} == {scene.root}
    ada = {"user_id": str(scene.ada)}

    def of_board(board_id: uuid.UUID | None) -> list[tuple[str, dict[str, Any]]]:
        return [(row.event.value, row.payload) for row in log[1:] if row.board_id == board_id]

    assert of_board(scene.shared) == [
        ("member.role_changed", {"user_id": str(scene.bob), "role": "owner"}),
        ("member.removed", ada),
    ]
    assert of_board(scene.other) == [("member.removed", ada)]
    assert of_board(scene.alone) == [("board.deleted", {"title": "Alone"})]
    assert of_board(None) == [("user.deleted", ada)]


async def test_everyone_viewing_the_boards_is_told(
    client: AsyncClient, scene: Scene, events: PubSub
) -> None:
    await delete_ada(client, scene)

    ada = {"user_id": str(scene.ada)}
    found = await all_events(events)
    assert [event for event in found if event[0] == scene.shared] == [
        (scene.shared, "member.role_changed", {"user_id": str(scene.bob), "role": "owner"}),
        (scene.shared, "member.removed", ada),
    ]
    assert [event for event in found if event[0] == scene.other] == [
        (scene.other, "member.removed", ada)
    ]
    assert [event for event in found if event[0] == scene.alone] == [
        (scene.alone, "board.deleted", {})
    ]
    # The account itself is an admin event: never sent live.
    assert len(found) == 4


async def test_it_counts_at_once(client: AsyncClient, scene: Scene) -> None:
    url = f"/api/v1/boards/{scene.shared}"
    # Both answers are saved in Redis: Ada may see the board, and Bob may not delete it.
    assert (await client.get(url, headers=scene.ada_headers)).status_code == 200
    assert (await client.delete(url, headers=scene.bob_headers)).status_code == 403

    await delete_ada(client, scene)

    assert (await client.get(url, headers=scene.ada_headers)).status_code == 401
    assert await get_redis().exists(f"user_permissions:{scene.ada}") == 0
    # Bob is the Owner now.
    assert (await client.delete(url, headers=scene.bob_headers)).status_code == 204


async def test_if_one_step_fails_nothing_changes_and_nobody_is_told(
    client: AsyncClient,
    db_session: AsyncSession,
    scene: Scene,
    events: PubSub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail(*_: object) -> None:
        raise RuntimeError("The database is gone.")

    # The very last step: all the boards were already passed on or deleted.
    monkeypatch.setattr("app.repositories.users.delete_user", fail)
    assert await delete_ada(client, scene) == 500

    owners = await rows(db_session, select(Board.owner_id).order_by(Board.title))
    assert owners == [scene.ada, scene.bob, scene.ada]
    assert await rows(db_session, select(User.id).where(User.id == scene.ada)) == [scene.ada]
    assert len(await rows(db_session, select(ActivityLog))) == 1
    assert await all_events(events) == []


async def test_the_events_come_after_the_commit(
    client: AsyncClient, db_session: AsyncSession, scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    still_there: list[int] = []

    async def look_at_the_database(*_: object) -> None:
        still_there.append(len(await rows(db_session, select(User.id).where(User.id == scene.ada))))

    monkeypatch.setattr("app.services.admin_users.clear_user_permissions", look_at_the_database)
    monkeypatch.setattr("app.services.admin_users.tell_left_boards", look_at_the_database)
    await delete_ada(client, scene)

    assert still_there == [0, 0]


# --- At the same moment (real, separate connections) ---


async def test_they_cannot_create_a_board_while_they_are_deleted(
    two_super_admins: list[User], clean_redis: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise the new board would belong to nobody, and the database would refuse the delete."""
    actor, target = two_super_admins
    factory = get_session_factory()
    waited: list[bool] = []

    async def create_a_board_first(*args: Any, **kwargs: Any) -> None:
        """Runs after we looked at their boards, and before the commit."""
        async with factory() as other:
            await other.execute(text("SET LOCAL lock_timeout = '100ms'"))
            with pytest.raises(DBAPIError, match="lock timeout"):
                await boards_service.create_board(
                    other, get_redis(), target, BoardCreate(title="Too late")
                )
            waited.append(True)
        await log_activity(*args, **kwargs)

    monkeypatch.setattr("app.services.admin_users.log_activity", create_a_board_first)
    async with factory() as session:
        await admin_users_service.delete_user(session, get_redis(), actor, target.id)

    assert waited == [True]
    async with factory() as session:
        assert await session.get(User, target.id) is None

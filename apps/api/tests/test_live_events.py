"""Tests for the live events: every saved change on a board is published to Redis
(FR-RT-04, FR-RT-05).

They listen on the board's real Redis channel, like the API containers will.
"""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from redis.asyncio.client import PubSub
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import BOARD_VIEWER_GROUP_KEY
from app.core.events import ActivityEvent
from app.core.redis import get_redis
from app.models.board import Board
from app.models.card import Card
from app.models.list import List
from app.models.user import User
from app.services.events import board_channel
from tests.helpers import make_card, make_list
from tests.test_boards_api import auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

# Redis has the message before the API answers, so it is already on its way to us.
WAIT_SECONDS = 0.2


@dataclass
class Scene:
    """A board with two lists. "To do" has two cards, "Done" is empty."""

    owner: User
    board: Board
    todo: List
    done: List
    first: Card
    second: Card
    pubsub: PubSub

    @property
    def url(self) -> str:
        return f"/api/v1/boards/{self.board.id}"

    async def events(self) -> list[dict[str, Any]]:
        """Every event published on the board since the last call."""
        found = []
        while message := await self.pubsub.get_message(timeout=WAIT_SECONDS):
            found.append(json.loads(message["data"]))
        return found

    async def only_event(self) -> dict[str, Any]:
        events = await self.events()
        assert len(events) == 1
        return events[0]


@pytest.fixture
async def scene(client: AsyncClient, db_session: AsyncSession) -> AsyncIterator[Scene]:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    todo = await make_list(db_session, board, "To do", Decimal(1))
    done = await make_list(db_session, board, "Done", Decimal(2))
    first = await make_card(db_session, todo, "First", Decimal(1))
    second = await make_card(db_session, todo, "Second", Decimal(2))

    async with get_redis().pubsub() as pubsub:
        await pubsub.subscribe(board_channel(board.id))
        # The first message only says that we are listening.
        confirmation = await pubsub.get_message(timeout=5)
        assert confirmation is not None
        yield Scene(owner, board, todo, done, first, second, pubsub)


# --- The message ---


async def test_an_event_says_what_where_who_and_when(client: AsyncClient, scene: Scene) -> None:
    await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.owner))

    event = await scene.only_event()
    assert set(event) == {"event", "board_id", "actor_id", "created_at", "payload"}
    assert event["event"] == "board.updated"
    assert event["board_id"] == str(scene.board.id)
    assert event["actor_id"] == str(scene.owner.id)
    # In UTC, with the time zone written in it.
    offset = datetime.fromisoformat(event["created_at"]).utcoffset()
    assert offset is not None
    assert offset.total_seconds() == 0


def test_every_event_key_is_a_resource_and_an_action() -> None:
    assert all(event.value.count(".") == 1 for event in ActivityEvent)


# --- One event for each change ---


async def test_editing_the_board_sends_only_what_changed(client: AsyncClient, scene: Scene) -> None:
    await client.patch(scene.url, json={"description": "  "}, headers=auth(scene.owner))

    assert (await scene.only_event())["payload"] == {"changes": {"description": None}}


async def test_deleting_the_board(client: AsyncClient, scene: Scene) -> None:
    await client.delete(scene.url, headers=auth(scene.owner))

    event = await scene.only_event()
    assert event["event"] == "board.deleted"
    assert event["board_id"] == str(scene.board.id)
    assert event["payload"] == {}


async def test_adding_a_list_sends_the_list(client: AsyncClient, scene: Scene) -> None:
    response = await client.post(
        f"{scene.url}/lists", json={"title": "Later"}, headers=auth(scene.owner)
    )

    event = await scene.only_event()
    assert event["event"] == "list.created"
    # The same list as in the answer, so the browser can use either one.
    assert event["payload"] == {"list": response.json()}


async def test_renaming_a_list(client: AsyncClient, scene: Scene) -> None:
    await client.patch(
        f"{scene.url}/lists/{scene.todo.id}", json={"title": "Next"}, headers=auth(scene.owner)
    )

    event = await scene.only_event()
    assert event["event"] == "list.updated"
    assert event["payload"] == {"list_id": str(scene.todo.id), "title": "Next"}


async def test_moving_a_list(client: AsyncClient, scene: Scene) -> None:
    await client.post(
        f"{scene.url}/lists/{scene.todo.id}/move",
        json={"after_list_id": str(scene.done.id)},
        headers=auth(scene.owner),
    )

    event = await scene.only_event()
    assert event["event"] == "list.moved"
    assert event["payload"] == {
        "list_id": str(scene.todo.id),
        "after_list_id": str(scene.done.id),
    }


async def test_deleting_a_list(client: AsyncClient, scene: Scene) -> None:
    await client.delete(f"{scene.url}/lists/{scene.todo.id}", headers=auth(scene.owner))

    # One event for the list. Its cards go with it, without events of their own.
    event = await scene.only_event()
    assert event["event"] == "list.deleted"
    assert event["payload"] == {"list_id": str(scene.todo.id)}


async def test_adding_a_card_sends_the_card(client: AsyncClient, scene: Scene) -> None:
    response = await client.post(
        f"{scene.url}/lists/{scene.done.id}/cards",
        json={"title": "Third"},
        headers=auth(scene.owner),
    )

    event = await scene.only_event()
    assert event["event"] == "card.created"
    assert event["payload"] == {"card": response.json()}


async def test_editing_a_card_sends_only_what_changed(client: AsyncClient, scene: Scene) -> None:
    await client.patch(
        f"{scene.url}/cards/{scene.first.id}",
        json={"version": 1, "due_date": "2027-01-15"},
        headers=auth(scene.owner),
    )

    event = await scene.only_event()
    assert event["event"] == "card.updated"
    assert event["payload"] == {
        "card_id": str(scene.first.id),
        "version": 2,
        "changes": {"due_date": "2027-01-15"},
    }


async def test_moving_a_card_says_from_where_to_where(client: AsyncClient, scene: Scene) -> None:
    await client.post(
        f"{scene.url}/cards/{scene.first.id}/move",
        json={"version": 1, "list_id": str(scene.done.id), "after_card_id": None},
        headers=auth(scene.owner),
    )

    event = await scene.only_event()
    assert event["event"] == "card.moved"
    assert event["payload"] == {
        "card_id": str(scene.first.id),
        "from_list_id": str(scene.todo.id),
        "to_list_id": str(scene.done.id),
        "after_card_id": None,
        "version": 2,
    }


async def test_deleting_a_card(client: AsyncClient, scene: Scene) -> None:
    await client.delete(f"{scene.url}/cards/{scene.first.id}", headers=auth(scene.owner))

    event = await scene.only_event()
    assert event["event"] == "card.deleted"
    assert event["payload"] == {"card_id": str(scene.first.id)}


async def test_assigning_and_unassigning_send_who_is_assigned_now(
    client: AsyncClient, scene: Scene
) -> None:
    url = f"{scene.url}/cards/{scene.first.id}/assignees/{scene.owner.id}"
    person = {"id": str(scene.owner.id), "display_name": scene.owner.display_name}

    await client.put(url, headers=auth(scene.owner))
    await client.delete(url, headers=auth(scene.owner))

    assigned, unassigned = await scene.events()
    assert assigned["event"] == unassigned["event"] == "card.updated"
    # The version stays the same: assigning is not an edit.
    card = {"card_id": str(scene.first.id), "version": 1}
    assert assigned["payload"] == {**card, "changes": {"assignees": [person]}}
    assert unassigned["payload"] == {**card, "changes": {"assignees": []}}


async def test_adding_editing_and_deleting_a_comment(client: AsyncClient, scene: Scene) -> None:
    url = f"{scene.url}/cards/{scene.first.id}/comments"
    headers = auth(scene.owner)

    comment = (await client.post(url, json={"body": "Hello"}, headers=headers)).json()
    await client.patch(f"{url}/{comment['id']}", json={"body": " Bye "}, headers=headers)
    await client.delete(f"{url}/{comment['id']}", headers=headers)

    created, updated, deleted = await scene.events()
    # Every one says which card it is about.
    ids = {"card_id": str(scene.first.id), "comment_id": comment["id"]}
    assert created["event"] == "comment.created"
    assert created["payload"] == {"card_id": str(scene.first.id), "comment": comment}
    assert updated["event"] == "comment.updated"
    assert updated["payload"] == {**ids, "body": "Bye"}
    assert deleted["event"] == "comment.deleted"
    assert deleted["payload"] == ids


# --- When there must be no event ---


async def test_a_refused_change_sends_nothing(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    viewer = await make_user(db_session, "viewer")
    await give(db_session, viewer, BOARD_VIEWER_GROUP_KEY, scene.board)
    card_url = f"{scene.url}/cards/{scene.first.id}"

    not_allowed = await client.delete(card_url, headers=auth(viewer))
    old_version = await client.patch(
        card_url, json={"version": 99, "title": "Late"}, headers=auth(scene.owner)
    )
    no_such_list = await client.delete(
        f"{scene.url}/lists/{uuid.uuid4()}", headers=auth(scene.owner)
    )
    not_allowed_comment = await client.post(
        f"{card_url}/comments", json={"body": "Hello"}, headers=auth(viewer)
    )

    assert [r.status_code for r in (not_allowed, old_version, no_such_list)] == [403, 409, 404]
    assert not_allowed_comment.status_code == 403
    assert await scene.events() == []


async def test_a_change_that_could_not_be_saved_sends_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    scene: Scene,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail() -> None:
        raise RuntimeError("The database went away.")

    monkeypatch.setattr(db_session, "commit", fail)

    response = await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.owner))

    assert response.status_code == 500
    assert await scene.events() == []


async def test_reading_sends_nothing(client: AsyncClient, scene: Scene) -> None:
    for path in ("", "/lists", "/cards", f"/cards/{scene.first.id}/comments"):
        assert (await client.get(scene.url + path, headers=auth(scene.owner))).status_code == 200

    assert await scene.events() == []


async def test_another_board_does_not_get_the_event(
    client: AsyncClient, db_session: AsyncSession, scene: Scene
) -> None:
    other = await board_owned_by(db_session, scene.owner, "Other")

    await client.patch(
        f"/api/v1/boards/{other.id}", json={"title": "New"}, headers=auth(scene.owner)
    )

    assert await scene.events() == []


# --- When Redis fails ---


async def test_the_change_is_saved_even_if_the_event_cannot_be_sent(
    client: AsyncClient,
    scene: Scene,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def fail(*_: object) -> None:
        raise RedisConnectionError("Redis went away.")

    monkeypatch.setattr(get_redis(), "publish", fail)

    response = await client.patch(scene.url, json={"title": "New"}, headers=auth(scene.owner))

    assert response.status_code == 200
    saved = await client.get(scene.url, headers=auth(scene.owner))
    assert saved.json()["title"] == "New"
    # We can still find out about it in the logs.
    assert "event not published" in caplog.messages

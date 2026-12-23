"""Tests for the activity log: every saved change on a board leaves one row (ADR 0012)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.events import ActivityEvent
from app.models.activity_log import ActivityLog
from app.models.board import Board
from app.models.user import User
from app.repositories import activity_log as activity_repo
from app.services.activity import log_activity
from tests.helpers import make_board, make_card, make_list
from tests.test_accept_invitation_api import accept, invite_guest
from tests.test_boards_api import auth, board_owned_by, give, make_user
from tests.test_invitations_api import verified_user

pytestmark = pytest.mark.anyio


@dataclass
class Scene:
    """A board with two lists and one card. Only IDs: reading the log empties the objects."""

    session: AsyncSession
    client: AsyncClient
    owner_id: uuid.UUID
    headers: dict[str, str]
    board_id: uuid.UUID
    todo_id: uuid.UUID
    done_id: uuid.UUID
    card_id: uuid.UUID

    @property
    def url(self) -> str:
        return f"/api/v1/boards/{self.board_id}"

    @property
    def card_url(self) -> str:
        return f"{self.url}/cards/{self.card_id}"

    async def call(self, method: str, url: str, json: Any = None) -> Any:
        """Call the API as the Owner. The change must work.

        The rollback drops everything that was not committed, as on a real server, where each
        request has its own session. Without it, the next call would commit a row that was
        written too late, and the test would not notice.
        """
        response = await self.client.request(method, url, json=json, headers=self.headers)
        await self.session.rollback()
        assert response.is_success, response.text
        return response.json() if response.content else None

    async def log(self, actor_id: uuid.UUID | None = None) -> list[tuple[str, dict[str, Any]]]:
        """The event and payload of every row of this board, oldest first.

        Checks that this user made every change (the Owner if not given).

        Only what was committed: the rollback is explained in `call`.
        """
        await self.session.rollback()
        rows = await self.session.scalars(
            select(ActivityLog)
            .where(ActivityLog.board_id == self.board_id)
            .order_by(ActivityLog.created_at, ActivityLog.id)
        )
        found = list(rows)
        assert all(row.actor_id == (actor_id or self.owner_id) for row in found)
        return [(row.event.value, row.payload) for row in found]


@pytest.fixture
async def scene(client: AsyncClient, db_session: AsyncSession) -> Scene:
    owner = await make_user(db_session, "owner")
    board = await board_owned_by(db_session, owner)
    todo = await make_list(db_session, board, "To do", Decimal(1))
    done = await make_list(db_session, board, "Done", Decimal(2))
    card = await make_card(db_session, todo, "First")
    await db_session.commit()
    return Scene(db_session, client, owner.id, auth(owner), board.id, todo.id, done.id, card.id)


async def member(scene: Scene, name: str, group_key: str) -> uuid.UUID:
    """Add a member to the board, and return their ID."""
    user = await make_user(scene.session, name)
    board = await scene.session.get_one(Board, scene.board_id)
    await give(scene.session, user, group_key, board)
    await scene.session.commit()
    return user.id


# --- One row for each change ---


async def test_editing_and_deleting_the_board(scene: Scene) -> None:
    await scene.call("PATCH", scene.url, {"title": "New"})
    await scene.call("DELETE", scene.url)

    # The board is gone, but the log still says which one it was.
    assert await scene.log() == [
        ("board.updated", {"changes": {"title": "New"}}),
        ("board.deleted", {"title": "New"}),
    ]


async def test_lists(scene: Scene) -> None:
    created = await scene.call("POST", f"{scene.url}/lists", {"title": "Later"})
    url = f"{scene.url}/lists/{created['id']}"
    await scene.call("PATCH", url, {"title": "Never"})
    await scene.call("POST", f"{url}/move", {"after_list_id": str(scene.todo_id)})
    await scene.call("DELETE", url)

    assert await scene.log() == [
        ("list.created", {"list": created}),
        ("list.updated", {"list_id": created["id"], "title": "Never"}),
        ("list.moved", {"list_id": created["id"], "after_list_id": str(scene.todo_id)}),
        ("list.deleted", {"list_id": created["id"], "title": "Never"}),
    ]


async def test_cards(scene: Scene) -> None:
    created = await scene.call("POST", f"{scene.url}/lists/{scene.todo_id}/cards", {"title": "New"})
    url = f"{scene.url}/cards/{created['id']}"
    await scene.call("PATCH", url, {"version": 1, "due_date": "2027-01-15"})
    move = {"version": 2, "list_id": str(scene.done_id), "after_card_id": None}
    await scene.call("POST", f"{url}/move", move)
    await scene.call("DELETE", url)

    card_id = {"card_id": created["id"]}
    assert await scene.log() == [
        ("card.created", {"card": created}),
        ("card.updated", {**card_id, "version": 2, "changes": {"due_date": "2027-01-15"}}),
        (
            "card.moved",
            {
                **card_id,
                "from_list_id": str(scene.todo_id),
                "to_list_id": str(scene.done_id),
                "after_card_id": None,
                "version": 3,
            },
        ),
        ("card.deleted", {**card_id, "title": "New"}),
    ]


async def test_assigning_and_unassigning_save_the_id_and_not_the_name(scene: Scene) -> None:
    sara = await member(scene, "sara", BOARD_EDITOR_GROUP_KEY)
    url = f"{scene.card_url}/assignees/{sara}"
    await scene.call("PUT", url)
    await scene.call("DELETE", url)

    card_id = {"card_id": str(scene.card_id)}
    assert await scene.log() == [
        ("card.updated", {**card_id, "assigned_user_id": str(sara)}),
        ("card.updated", {**card_id, "unassigned_user_id": str(sara)}),
    ]


async def test_comments_never_save_their_text(scene: Scene) -> None:
    url = f"{scene.card_url}/comments"
    comment = await scene.call("POST", url, {"body": "Secret one"})
    await scene.call("PATCH", f"{url}/{comment['id']}", {"body": "Secret two"})
    await scene.call("DELETE", f"{url}/{comment['id']}")

    ids = {"card_id": str(scene.card_id), "comment_id": comment["id"]}
    assert await scene.log() == [
        ("comment.created", ids),
        ("comment.updated", ids),
        ("comment.deleted", ids),
    ]


async def test_changing_a_role_and_removing_a_member(scene: Scene) -> None:
    sara = await member(scene, "sara", BOARD_VIEWER_GROUP_KEY)
    url = f"{scene.url}/members/{sara}"
    await scene.call("PATCH", url, {"role": "editor"})
    # The role they already have: nothing changes, so there is nothing to log.
    await scene.call("PATCH", url, {"role": "editor"})
    await scene.call("DELETE", url)

    assert await scene.log() == [
        ("member.role_changed", {"user_id": str(sara), "role": "editor"}),
        ("member.removed", {"user_id": str(sara)}),
    ]


async def test_joining_with_an_invitation_saves_no_name_and_no_email(scene: Scene) -> None:
    guest = await verified_user(scene.session, "guest")
    guest_id = guest.id
    await invite_guest(scene.session, await scene.session.get_one(Board, scene.board_id))
    await scene.session.commit()

    assert (await accept(scene.client, guest)).status_code == 200

    assert await scene.log(actor_id=guest_id) == [
        ("member.added", {"user_id": str(guest_id), "role": "editor"})
    ]


async def test_removing_or_demoting_the_owner_also_logs_the_new_owner(scene: Scene) -> None:
    root = await make_user(scene.session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    root_id, scene.headers = root.id, auth(root)
    sara = await member(scene, "sara", BOARD_EDITOR_GROUP_KEY)
    role_changed = "member.role_changed"

    # Demote the Owner, so Sara gets the board. Then remove Sara, so it goes back.
    await scene.call("PATCH", f"{scene.url}/members/{scene.owner_id}", {"role": "viewer"})
    await scene.call("DELETE", f"{scene.url}/members/{sara}")
    # Now nobody else is left, so the board is deleted with its Owner.
    await scene.call("DELETE", f"{scene.url}/members/{scene.owner_id}")

    log = await scene.log(actor_id=root_id)
    assert log[:4] == [
        (role_changed, {"user_id": str(sara), "role": "owner"}),
        (role_changed, {"user_id": str(scene.owner_id), "role": "viewer"}),
        (role_changed, {"user_id": str(scene.owner_id), "role": "owner"}),
        ("member.removed", {"user_id": str(sara)}),
    ]
    assert [event for event, _ in log[4:]] == ["board.deleted"]


# --- When there must be no row ---


async def test_reading_and_refused_changes_leave_no_row(scene: Scene) -> None:
    viewer = await member(scene, "viewer", BOARD_VIEWER_GROUP_KEY)
    viewer_headers = auth(await scene.session.get_one(User, viewer))

    await scene.call("GET", scene.url)
    refused = await scene.client.delete(scene.card_url, headers=viewer_headers)
    stale = await scene.client.patch(
        scene.card_url, json={"version": 99, "title": "Late"}, headers=scene.headers
    )

    assert [refused.status_code, stale.status_code] == [403, 409]
    assert await scene.log() == []


async def test_a_change_that_cannot_be_logged_is_not_saved(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*_: object, **__: object) -> None:
        raise RuntimeError("The log cannot be written.")

    monkeypatch.setattr(activity_repo, "add_activity", fail)

    response = await scene.client.patch(scene.url, json={"title": "New"}, headers=scene.headers)

    assert response.status_code == 500
    await scene.session.rollback()
    board = await scene.session.get_one(Board, scene.board_id)
    assert board.title != "New"


# --- The table itself ---


async def test_the_database_knows_every_event(db_session: AsyncSession) -> None:
    """`alembic check` does not notice a new event, so this test does."""
    names = await db_session.scalar(text("SELECT enum_range(NULL::activity_event)::text[]"))
    assert names == [event.value for event in ActivityEvent]


async def test_deleting_the_user_keeps_the_row(db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    sara = await make_user(db_session, "sara")
    board = await make_board(db_session, owner)
    await log_activity(
        db_session, ActivityEvent.LIST_DELETED, board_id=board.id, actor_id=sara.id, payload={}
    )

    await db_session.execute(delete(User).where(User.id == sara.id))

    row = (await db_session.execute(select(ActivityLog.board_id, ActivityLog.actor_id))).one()
    assert row == (board.id, None)


async def test_rows_saved_together_keep_their_order(db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    for number in range(5):
        await log_activity(
            db_session,
            ActivityEvent.GROUP_CREATED,
            # An admin event belongs to no board.
            board_id=None,
            actor_id=owner.id,
            payload={"number": number},
        )

    rows = await db_session.scalars(select(ActivityLog.payload).order_by(ActivityLog.created_at))
    assert [payload["number"] for payload in rows] == [0, 1, 2, 3, 4]

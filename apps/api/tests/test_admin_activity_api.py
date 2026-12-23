"""Tests for reading the activity log (FR-ADM-09). What is saved in it: test_activity_log.py."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
)
from app.core.events import ActivityEvent
from app.models.activity_log import ActivityLog
from app.models.user import User
from app.services.activity import ACTIVITIES_PER_PAGE, log_activity
from tests.helpers import make_card, make_list
from tests.test_admin_groups_api import GROUPS_URL, create, user_with
from tests.test_admin_users_api import USERS_URL
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

ACTIVITY_URL = "/api/v1/admin/activity"


@pytest.fixture
async def root(db_session: AsyncSession) -> User:
    return await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)


@pytest.fixture
async def ada(db_session: AsyncSession) -> User:
    return await make_user(db_session, "ada")


async def read(client: AsyncClient, actor: User, **params: Any) -> dict[str, Any]:
    response = await client.get(ACTIVITY_URL, params=params, headers=auth(actor))
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def numbers(client: AsyncClient, actor: User, **params: Any) -> list[int]:
    """The numbers of the rows made with `add`, in the order of the answer."""
    page = await read(client, actor, **params)
    return [activity["payload"]["number"] for activity in page["activities"]]


async def add(
    session: AsyncSession,
    actor: User,
    number: int,
    *,
    event: ActivityEvent = ActivityEvent.LIST_DELETED,
    board_id: uuid.UUID | None = None,
) -> None:
    await log_activity(
        session, event, board_id=board_id, actor_id=actor.id, payload={"number": number}
    )


# --- Who may read it (every built-in group) ---


@pytest.mark.parametrize("group_key", [group.key for group in BUILTIN_GROUPS])
async def test_only_a_super_admin_and_an_auditor_may_read(
    client: AsyncClient, db_session: AsyncSession, root: User, group_key: str
) -> None:
    params = {}
    if group_key in BOARD_GROUPS:
        # Not even the Owner may read the log of their own board.
        board = await board_owned_by(db_session, root)
        actor = await make_user(db_session, "actor")
        await give(db_session, actor, group_key, board)
        params = {"board_id": str(board.id)}
    else:
        actor = await make_user(db_session, "actor", system_group=group_key)

    response = await client.get(ACTIVITY_URL, params=params, headers=auth(actor))

    allowed = group_key in {SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY}
    assert response.status_code == (200 if allowed else 403)


async def test_a_custom_group_with_only_this_permission_may_read(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    reader = await user_with(client, db_session, root, "reader", "activity.read")
    [created] = (await read(client, reader))["activities"]
    assert created["event"] == "group.created"


async def test_it_needs_a_log_in(client: AsyncClient) -> None:
    assert (await client.get(ACTIVITY_URL)).status_code == 401


# --- One row, and the names ---


async def test_what_a_board_event_shows(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    board = await board_owned_by(db_session, ada, "Roadmap")
    todo = await make_list(db_session, board, "To do")
    done = await make_list(db_session, board, "Done")
    card = await make_card(db_session, todo, "Write the report")
    sara = await make_user(db_session, "sara")
    await give(db_session, sara, BOARD_EDITOR_GROUP_KEY, board)
    url = f"/api/v1/boards/{board.id}/cards/{card.id}"
    move = {"version": 1, "list_id": str(done.id), "after_card_id": None}
    assert (await client.post(f"{url}/move", json=move, headers=auth(ada))).is_success
    assert (await client.put(f"{url}/assignees/{sara.id}", headers=auth(ada))).is_success

    page = await read(client, root)

    assigned, moved = page["activities"]
    created_at = datetime.fromisoformat(moved.pop("created_at"))
    assert abs((datetime.now(UTC) - created_at).total_seconds()) < 60
    assert uuid.UUID(moved.pop("id"))
    assert moved == {
        "event": "card.moved",
        "board_id": str(board.id),
        "actor_id": str(ada.id),
        "payload": {
            "card_id": str(card.id),
            "from_list_id": str(todo.id),
            "to_list_id": str(done.id),
            "after_card_id": None,
            "version": 2,
        },
    }
    assert assigned["payload"]["assigned_user_id"] == str(sara.id)
    # Only names, never an email.
    assert page["names"] == {
        str(ada.id): "ada",
        str(sara.id): "sara",
        str(board.id): "Roadmap",
        str(card.id): "Write the report",
        str(todo.id): "To do",
        str(done.id): "Done",
    }
    assert page["has_more"] is False


async def test_what_an_admin_event_shows(client: AsyncClient, root: User, ada: User) -> None:
    group = await create(client, root, name="Help desk")
    url = f"{USERS_URL}/{ada.id}/groups/{group['id']}"
    assert (await client.put(url, headers=auth(root))).is_success

    page = await read(client, root, event="group.assigned")

    [given] = page["activities"]
    assert given["board_id"] is None
    assert given["payload"] == {"user_id": str(ada.id), "group_id": group["id"]}
    assert page["names"] == {
        str(root.id): "root",
        str(ada.id): "ada",
        group["id"]: "Help desk",
    }


async def test_names_are_the_names_of_today(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    await add(db_session, ada, 1)
    ada.display_name = "Ada Lovelace"
    await db_session.flush()

    assert (await read(client, root))["names"] == {str(ada.id): "Ada Lovelace"}


async def test_a_deleted_account_has_no_name(client: AsyncClient, root: User, ada: User) -> None:
    ada_id, headers = str(ada.id), auth(ada)
    board = await client.post("/api/v1/boards", json={"title": "Mine"}, headers=headers)
    url = f"/api/v1/boards/{board.json()['id']}"
    assert (await client.patch(url, json={"title": "Hers"}, headers=headers)).is_success
    assert (await client.delete(f"{USERS_URL}/{ada_id}", headers=auth(root))).is_success

    page = await read(client, root)

    events = {activity["event"]: activity for activity in page["activities"]}
    assert events["board.updated"]["actor_id"] is None
    assert events["user.deleted"]["payload"] == {"user_id": ada_id}
    assert ada_id not in page["names"]


async def test_a_deleted_board_keeps_its_last_title(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    board = await board_owned_by(db_session, ada, "First")
    other = await board_owned_by(db_session, ada, "Still here")
    await add(db_session, ada, 1, board_id=other.id)
    board_id, url = str(board.id), f"/api/v1/boards/{board.id}"
    assert (await client.patch(url, json={"title": "Last"}, headers=auth(ada))).is_success
    assert (await client.delete(url, headers=auth(ada))).is_success

    # Also on a page without the row that says it was deleted.
    page = await read(client, root, event="board.updated")
    assert page["names"][board_id] == "Last"
    # And as a filter that matches nothing.
    page = await read(client, root, event="card.moved", board_id=board_id)
    assert page["names"] == {board_id: "Last"}

    names = (await read(client, root))["names"]
    assert [names[board_id], names[str(other.id)]] == ["Last", "Still here"]


# --- The filters ---


async def test_each_filter_and_all_of_them_together(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    board_id = (await board_owned_by(db_session, ada)).id
    created = ActivityEvent.GROUP_CREATED
    await add(db_session, ada, 1, board_id=board_id)
    await add(db_session, root, 2, board_id=board_id)
    await add(db_session, ada, 3)
    await add(db_session, ada, 4, board_id=board_id, event=created)

    assert await numbers(client, root) == [4, 3, 2, 1]
    assert await numbers(client, root, board_id=board_id) == [4, 2, 1]
    assert await numbers(client, root, actor_id=ada.id) == [4, 3, 1]
    assert await numbers(client, root, event="list.deleted") == [3, 2, 1]
    together = {"board_id": board_id, "actor_id": ada.id, "event": "list.deleted"}
    assert await numbers(client, root, **together) == [1]


async def test_the_user_filter_is_about_who_made_the_change(
    client: AsyncClient, root: User, ada: User
) -> None:
    assert (await client.post(f"{USERS_URL}/{ada.id}/deactivate", headers=auth(root))).is_success

    assert len((await read(client, root, actor_id=root.id))["activities"]) == 1
    # No rows, but the page still needs the name in the filter.
    page = await read(client, root, actor_id=ada.id)
    assert page["activities"] == []
    assert page["names"] == {str(ada.id): "ada"}


async def test_a_filter_that_matches_nothing_is_an_empty_page(
    client: AsyncClient, root: User
) -> None:
    page = await read(client, root, board_id=uuid.uuid4())
    assert page == {"activities": [], "names": {}, "has_more": False}


@pytest.mark.parametrize("params", [{"event": "card.exploded"}, {"board_id": "1"}])
async def test_an_unknown_event_or_a_wrong_id_is_refused(
    client: AsyncClient, root: User, params: dict[str, str]
) -> None:
    response = await client.get(ACTIVITY_URL, params=params, headers=auth(root))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- More than one page ---


async def test_the_pages_show_every_row_once_also_when_new_ones_arrive(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    board_id = (await board_owned_by(db_session, ada)).id
    # All at the same moment, so only the ID decides the order.
    moment = datetime(2026, 12, 1, tzinfo=UTC)
    db_session.add_all(
        ActivityLog(
            event=ActivityEvent.LIST_DELETED,
            board_id=board_id,
            actor_id=ada.id,
            payload={"number": number},
            created_at=moment,
        )
        for number in range(ACTIVITIES_PER_PAGE + 1)
    )
    await db_session.flush()
    # An older one of no board: the filter must also count on the second page.
    db_session.add(
        ActivityLog(
            event=ActivityEvent.LIST_DELETED,
            actor_id=ada.id,
            payload={"number": -1},
            created_at=datetime(2026, 11, 1, tzinfo=UTC),
        )
    )
    await db_session.flush()

    first = await read(client, root, board_id=board_id)
    await add(db_session, ada, 999, board_id=board_id)
    last_id = first["activities"][-1]["id"]
    second = await read(client, root, board_id=board_id, before=last_id)

    assert [len(first["activities"]), len(second["activities"])] == [ACTIVITIES_PER_PAGE, 1]
    assert [first["has_more"], second["has_more"]] == [True, False]
    seen = [row["payload"]["number"] for row in first["activities"] + second["activities"]]
    assert sorted(seen) == list(range(ACTIVITIES_PER_PAGE + 1))


async def test_exactly_one_full_page_has_no_more(
    client: AsyncClient, db_session: AsyncSession, root: User
) -> None:
    for number in range(ACTIVITIES_PER_PAGE):
        await add(db_session, root, number)

    page = await read(client, root)

    assert len(page["activities"]) == ACTIVITIES_PER_PAGE
    assert page["has_more"] is False


async def test_before_an_unknown_row_is_404(client: AsyncClient, root: User) -> None:
    response = await client.get(
        ACTIVITY_URL, params={"before": str(uuid.uuid4())}, headers=auth(root)
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_reading_the_log_leaves_no_row(client: AsyncClient, root: User) -> None:
    await read(client, root)
    assert (await client.get(GROUPS_URL, headers=auth(root))).is_success
    assert (await read(client, root))["activities"] == []

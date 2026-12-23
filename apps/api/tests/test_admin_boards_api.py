"""Tests for the admin list of every board (FR-ADM-10)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    BUILTIN_GROUPS,
    SUPER_ADMIN_GROUP_KEY,
)
from app.models.user import User
from app.routers.admin_boards import SEARCH_MAX_LENGTH
from app.services.admin_boards import BOARDS_PER_PAGE
from tests.helpers import make_card, make_list
from tests.test_admin_groups_api import user_with
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user

pytestmark = pytest.mark.anyio

BOARDS_URL = "/api/v1/admin/boards"


@pytest.fixture
async def root(db_session: AsyncSession) -> User:
    return await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)


@pytest.fixture
async def ada(db_session: AsyncSession) -> User:
    return await make_user(db_session, "ada")


async def read(client: AsyncClient, actor: User, **params: str) -> dict[str, Any]:
    response = await client.get(BOARDS_URL, params=params, headers=auth(actor))
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def titles(client: AsyncClient, actor: User, search: str) -> set[str]:
    return {board["title"] for board in (await read(client, actor, search=search))["boards"]}


# --- Who may read it (every built-in group) ---


@pytest.mark.parametrize("group_key", [group.key for group in BUILTIN_GROUPS])
async def test_only_a_super_admin_and_an_auditor_may_read(
    client: AsyncClient, db_session: AsyncSession, root: User, group_key: str
) -> None:
    if group_key in BOARD_GROUPS:
        # They may view this board, but not the list of every board.
        actor = await make_user(db_session, "actor")
        await give(db_session, actor, group_key, await board_owned_by(db_session, root))
    else:
        actor = await make_user(db_session, "actor", system_group=group_key)

    response = await client.get(BOARDS_URL, headers=auth(actor))

    allowed = group_key in {SUPER_ADMIN_GROUP_KEY, AUDITOR_GROUP_KEY}
    assert response.status_code == (200 if allowed else 403)


async def test_it_needs_a_log_in(client: AsyncClient) -> None:
    assert (await client.get(BOARDS_URL)).status_code == 401


# --- What it shows ---


async def test_what_the_list_shows(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    busy = await board_owned_by(db_session, ada, "Busy")
    empty = await board_owned_by(db_session, ada, "Empty")
    await give(db_session, await make_user(db_session, "sara"), BOARD_EDITOR_GROUP_KEY, busy)
    await give(db_session, await make_user(db_session, "omar"), BOARD_VIEWER_GROUP_KEY, busy)
    # Cards in two lists: the count is of the whole board.
    todo = await make_list(db_session, busy, "To do", Decimal(1))
    done = await make_list(db_session, busy, "Done", Decimal(2))
    for list_, position in [(todo, 1), (todo, 2), (done, 1), (done, 2)]:
        await make_card(db_session, list_, position=Decimal(position))

    page = await read(client, root)

    assert page["has_more"] is False
    boards = {board["title"]: board for board in page["boards"]}
    # Exactly these fields: no email of the Owner.
    assert boards["Busy"] == {
        "id": str(busy.id),
        "title": "Busy",
        "created_at": boards["Busy"]["created_at"],
        "owner": {"id": str(ada.id), "display_name": "ada"},
        "member_count": 3,
        "card_count": 4,
    }
    assert boards["Empty"]["id"] == str(empty.id)
    assert (boards["Empty"]["member_count"], boards["Empty"]["card_count"]) == (1, 0)


async def test_without_any_board_the_list_is_empty(client: AsyncClient, root: User) -> None:
    assert await read(client, root) == {"boards": [], "has_more": False}


# --- The search ---


async def test_searching_in_titles_and_in_the_name_and_email_of_the_owner(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    ada.display_name = "Countess Lovelace"
    await board_owned_by(db_session, ada, "Roadmap")
    await board_owned_by(db_session, ada, "100% done")
    sara = await make_user(db_session, "sara")
    shared = await board_owned_by(db_session, sara, "Marketing")
    # Ada is a member there, but not the Owner.
    await give(db_session, ada, BOARD_EDITOR_GROUP_KEY, shared)

    assert await titles(client, root, "ROAD") == {"Roadmap"}
    assert await titles(client, root, "lovelace") == {"Roadmap", "100% done"}
    assert await titles(client, root, "SARA@example") == {"Marketing"}
    # A % is a normal character.
    assert await titles(client, root, "%") == {"100% done"}
    assert await titles(client, root, "nothing like this") == set()


async def test_without_user_view_the_search_does_not_look_in_emails(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    await board_owned_by(db_session, ada, "Roadmap")
    reader = await user_with(client, db_session, root, "reader", "board.view")

    assert await titles(client, reader, "ada") == {"Roadmap"}
    assert await titles(client, reader, "ada@example.com") == set()


async def test_a_too_long_search_is_refused(client: AsyncClient, root: User) -> None:
    params = {"search": "x" * (SEARCH_MAX_LENGTH + 1)}
    response = await client.get(BOARDS_URL, params=params, headers=auth(root))
    assert response.status_code == 422


# --- More than one page ---


async def test_the_list_loads_in_pages_newest_first(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for number in range(BOARDS_PER_PAGE + 2):
        board = await board_owned_by(db_session, ada, f"Plan {number}")
        # Two boards share each moment, so the ID has to break the tie.
        board.created_at = start + timedelta(minutes=(number + 1) // 2)
    other = await board_owned_by(db_session, ada, "Other")
    other.created_at = start - timedelta(days=1)
    await db_session.flush()

    first = await read(client, root, search="plan")
    second = await read(client, root, search="plan", before=first["boards"][-1]["id"])

    assert (len(first["boards"]), first["has_more"]) == (BOARDS_PER_PAGE, True)
    assert (len(second["boards"]), second["has_more"]) == (2, False)
    boards = first["boards"] + second["boards"]
    assert len({board["id"] for board in boards}) == BOARDS_PER_PAGE + 2
    dates = [board["created_at"] for board in boards]
    assert dates == sorted(dates, reverse=True)


async def test_a_full_last_page_has_no_more(
    client: AsyncClient, db_session: AsyncSession, root: User, ada: User
) -> None:
    for number in range(BOARDS_PER_PAGE):
        await board_owned_by(db_session, ada, f"Plan {number}")

    page = await read(client, root)

    assert (len(page["boards"]), page["has_more"]) == (BOARDS_PER_PAGE, False)


async def test_before_an_unknown_board_is_404(client: AsyncClient, root: User) -> None:
    params = {"before": str(uuid.uuid4())}
    response = await client.get(BOARDS_URL, params=params, headers=auth(root))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"

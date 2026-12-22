"""Tests for assigning and unassigning (FR-CRD-02, FR-CRD-06, FR-ADM-05).

Every built-in group is tried on both endpoints, as the Definition of Done asks.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    AUDITOR_GROUP_KEY,
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
    SUPER_ADMIN_GROUP_KEY,
    USER_GROUP_KEY,
)
from app.core.database import get_engine
from app.models.card_assignee import CardAssignee
from app.models.user import User
from tests.helpers import make_assignee, make_card, make_list
from tests.test_boards_api import BOARD_GROUPS, auth, board_owned_by, give, make_user
from tests.test_cards_api import board_with_list, card_url, cards_url

pytestmark = pytest.mark.anyio

# Who may assign: everyone who may edit a card.
CAN_ASSIGN = [BOARD_OWNER_GROUP_KEY, BOARD_ADMIN_GROUP_KEY, BOARD_EDITOR_GROUP_KEY]

METHODS = ["PUT", "DELETE"]


def assignee_url(board_id: uuid.UUID, card_id: uuid.UUID, user_id: uuid.UUID) -> str:
    return f"{card_url(board_id, card_id)}/assignees/{user_id}"


def as_json(*users: User) -> list[dict[str, str]]:
    return [{"id": str(user.id), "display_name": user.display_name} for user in users]


async def assigned_ids(session: AsyncSession, card_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await session.scalars(
        select(CardAssignee.user_id).where(CardAssignee.card_id == card_id)
    )
    return set(rows)


@contextmanager
def count_queries_on(table: str) -> Iterator[list[str]]:
    """Collect the SQL statements that mention this table inside the `with` block."""
    statements: list[str] = []

    def remember(_c: object, _cur: object, statement: str, *_: object) -> None:
        if table in statement:
            statements.append(statement)

    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", remember)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", remember)


# --- Who may assign and unassign ---


@pytest.mark.parametrize("group_key", CAN_ASSIGN)
async def test_an_owner_an_admin_and_an_editor_can_assign_and_unassign(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)
    url = assignee_url(board.id, card.id, owner.id)

    assigned = await client.put(url, headers=auth(member))

    assert assigned.status_code == 200
    assert assigned.json()["id"] == str(card.id)
    # Exactly these two fields: no email.
    assert assigned.json()["assignees"] == as_json(owner)
    assert await assigned_ids(db_session, card.id) == {owner.id}

    unassigned = await client.delete(url, headers=auth(member))

    assert unassigned.status_code == 204
    assert unassigned.content == b""
    assert await assigned_ids(db_session, card.id) == set()


async def test_a_super_admin_can_assign_and_unassign_on_any_board(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    admin = await make_user(db_session, "root", system_group=SUPER_ADMIN_GROUP_KEY)
    url = assignee_url(board.id, card.id, owner.id)

    assert (await client.put(url, headers=auth(admin))).status_code == 200
    assert (await client.delete(url, headers=auth(admin))).status_code == 204


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("who", ["viewer", "auditor"])
async def test_a_viewer_and_an_auditor_get_403(
    client: AsyncClient, db_session: AsyncSession, who: str, method: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    already = await make_user(db_session, "already")
    await make_assignee(db_session, card, already)
    if who == "viewer":
        reader = await make_user(db_session, who)
        await give(db_session, reader, BOARD_VIEWER_GROUP_KEY, board)
    else:
        reader = await make_user(db_session, who, system_group=AUDITOR_GROUP_KEY)
    # PUT tries to add the owner, DELETE tries to remove the person already there.
    target = owner if method == "PUT" else already

    response = await client.request(
        method, assignee_url(board.id, card.id, target.id), headers=auth(reader)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await assigned_ids(db_session, card.id) == {already.id}


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, None])
async def test_a_stranger_gets_404(
    client: AsyncClient, db_session: AsyncSession, system_group: str | None, method: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    stranger = await make_user(db_session, "stranger", system_group=system_group)

    response = await client.request(
        method, assignee_url(board.id, card.id, owner.id), headers=auth(stranger)
    )

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Board not found."


@pytest.mark.parametrize("method", METHODS)
async def test_a_token_is_needed(client: AsyncClient, method: str) -> None:
    url = assignee_url(uuid.uuid4(), uuid.uuid4(), uuid.uuid4())

    assert (await client.request(method, url)).status_code == 401


# --- Who can be assigned: only board members ---


@pytest.mark.parametrize("group_key", BOARD_GROUPS)
async def test_every_board_member_can_be_assigned_even_a_viewer(
    client: AsyncClient, db_session: AsyncSession, group_key: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    member = await make_user(db_session, "member")
    await give(db_session, member, group_key, board)

    response = await client.put(assignee_url(board.id, card.id, member.id), headers=auth(owner))

    assert response.status_code == 200
    assert response.json()["assignees"] == as_json(member)


@pytest.mark.parametrize("system_group", [USER_GROUP_KEY, SUPER_ADMIN_GROUP_KEY])
async def test_a_user_who_is_not_a_member_cannot_be_assigned(
    client: AsyncClient, db_session: AsyncSession, system_group: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    # A member of another board, and even a Super Admin, is not a member of this one.
    outsider = await make_user(db_session, "outsider", system_group=system_group)
    await board_owned_by(db_session, outsider, "Their own board")

    response = await client.put(assignee_url(board.id, card.id, outsider.id), headers=auth(owner))
    unknown = await client.put(assignee_url(board.id, card.id, uuid.uuid4()), headers=auth(owner))

    assert response.status_code == unknown.status_code == 404
    # The same answer as for a user who does not exist, so it does not reveal accounts.
    assert response.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert await assigned_ids(db_session, card.id) == set()


async def test_somebody_who_is_no_longer_a_member_can_be_unassigned(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    former = await make_user(db_session, "former")
    await make_assignee(db_session, card, former)

    response = await client.delete(assignee_url(board.id, card.id, former.id), headers=auth(owner))

    assert response.status_code == 204
    assert await assigned_ids(db_session, card.id) == set()


# --- The card ---


@pytest.mark.parametrize("method", METHODS)
async def test_a_card_that_does_not_exist_or_is_on_another_board_gets_404(
    client: AsyncClient, db_session: AsyncSession, method: str
) -> None:
    owner = await make_user(db_session, "owner")
    board, _ = await board_with_list(db_session, owner)
    other_board = await board_owned_by(db_session, owner, "Other board")
    other_card = await make_card(db_session, await make_list(db_session, other_board))
    await make_assignee(db_session, other_card, owner)
    editor = await make_user(db_session, "editor")
    await give(db_session, editor, BOARD_EDITOR_GROUP_KEY, board)

    for card_id, user_id in [(uuid.uuid4(), editor.id), (other_card.id, owner.id)]:
        response = await client.request(
            method, assignee_url(board.id, card_id, user_id), headers=auth(editor)
        )
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "Card not found."

    assert await assigned_ids(db_session, other_card.id) == {owner.id}


async def test_repeating_a_request_changes_nothing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)
    url = assignee_url(board.id, card.id, owner.id)

    for _ in range(2):
        response = await client.put(url, headers=auth(owner))
        assert response.status_code == 200
        assert response.json()["assignees"] == as_json(owner)
    for _ in range(2):
        assert (await client.delete(url, headers=auth(owner))).status_code == 204


async def test_assigning_does_not_change_the_version_so_an_open_edit_still_saves(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)
    card = await make_card(db_session, list_)

    assigned = await client.put(assignee_url(board.id, card.id, owner.id), headers=auth(owner))
    edited = await client.patch(
        card_url(board.id, card.id), json={"version": 1, "title": "Edited"}, headers=auth(owner)
    )

    assert assigned.json()["version"] == 1
    assert edited.status_code == 200
    # And an edit keeps the assignees.
    assert edited.json()["assignees"] == as_json(owner)


# --- Assignees in the card answers (FR-CRD-02) ---


async def test_a_new_card_has_no_assignees(client: AsyncClient, db_session: AsyncSession) -> None:
    owner = await make_user(db_session, "owner")
    board, list_ = await board_with_list(db_session, owner)

    response = await client.post(
        f"/api/v1/boards/{board.id}/lists/{list_.id}/cards",
        json={"title": "Write"},
        headers=auth(owner),
    )

    assert response.status_code == 201
    assert response.json()["assignees"] == []


async def test_the_cards_show_their_own_assignees_sorted_by_name(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    owner = await make_user(db_session, "zoe")
    ada = await make_user(db_session, "ada")
    board, list_ = await board_with_list(db_session, owner)
    shared = await make_card(db_session, list_, "Shared")
    alone = await make_card(db_session, list_, "Alone")
    nobody = await make_card(db_session, list_, "Nobody")
    await make_assignee(db_session, shared, owner)
    await make_assignee(db_session, shared, ada)
    await make_assignee(db_session, alone, owner)
    headers = auth(owner)
    expected = {
        str(shared.id): as_json(ada, owner),
        str(alone.id): as_json(owner),
        str(nobody.id): [],
    }
    board_id, shared_id = board.id, shared.id
    # Forget the cards, so the API has to load them like in a real request.
    db_session.expunge_all()

    with count_queries_on("card_assignees") as queries:
        all_cards = await client.get(cards_url(board_id), headers=headers)

    assert {card["id"]: card["assignees"] for card in all_cards.json()} == expected
    # One query for the assignees of all the cards, not one per card.
    assert len(queries) == 1
    one_card = await client.get(card_url(board_id, shared_id), headers=headers)
    assert one_card.json()["assignees"] == expected[str(shared_id)]

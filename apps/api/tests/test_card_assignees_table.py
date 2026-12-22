"""Tests for the card_assignees table: the rules the database itself guarantees
(docs/data-model.md, FR-CRD-06).
"""

import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_assignee import CardAssignee
from app.models.list import List
from app.models.user import User
from tests.helpers import make_assignee, make_board, make_card, make_list
from tests.test_permission_tables import make_user, refused_by_database

pytestmark = pytest.mark.anyio


async def pairs(session: AsyncSession) -> set[tuple[uuid.UUID, uuid.UUID]]:
    rows = await session.execute(select(CardAssignee.card_id, CardAssignee.user_id))
    return {(card_id, user_id) for card_id, user_id in rows}


async def test_a_card_can_have_many_assignees_and_a_user_many_cards(
    db_session: AsyncSession,
) -> None:
    ada = await make_user(db_session, "ada@example.com")
    grace = await make_user(db_session, "grace@example.com")
    list_ = await make_list(db_session, await make_board(db_session, ada))
    first = await make_card(db_session, list_, "First")
    second = await make_card(db_session, list_, "Second")

    await make_assignee(db_session, first, ada)
    await make_assignee(db_session, first, grace)
    await make_assignee(db_session, second, ada)

    assert await pairs(db_session) == {
        (first.id, ada.id),
        (first.id, grace.id),
        (second.id, ada.id),
    }


async def test_a_user_cannot_be_assigned_twice_to_the_same_card(db_session: AsyncSession) -> None:
    ada = await make_user(db_session)
    card = await make_card(
        db_session, await make_list(db_session, await make_board(db_session, ada))
    )
    await make_assignee(db_session, card, ada)
    # Forget the first row, so that the database (not SQLAlchemy) refuses the second one.
    db_session.expunge_all()

    async with refused_by_database(db_session, "pk_card_assignees"):
        db_session.add(CardAssignee(card_id=card.id, user_id=ada.id))
        await db_session.flush()


async def test_the_card_and_the_user_must_exist(db_session: AsyncSession) -> None:
    ada = await make_user(db_session)
    card = await make_card(
        db_session, await make_list(db_session, await make_board(db_session, ada))
    )

    async with refused_by_database(db_session, "fk_card_assignees_card_id_cards"):
        db_session.add(CardAssignee(card_id=uuid.uuid4(), user_id=ada.id))
        await db_session.flush()
    async with refused_by_database(db_session, "fk_card_assignees_user_id_users"):
        db_session.add(CardAssignee(card_id=card.id, user_id=uuid.uuid4()))
        await db_session.flush()


async def test_deleting_a_card_or_its_list_removes_only_its_assignments(
    db_session: AsyncSession,
) -> None:
    ada = await make_user(db_session)
    board = await make_board(db_session, ada)
    list_ = await make_list(db_session, board)
    other_list = await make_list(db_session, board, "Other")
    doomed = await make_card(db_session, list_, "Doomed")
    kept = await make_card(db_session, list_, "Kept")
    in_other_list = await make_card(db_session, other_list, "In the other list")
    for card in [doomed, kept, in_other_list]:
        await make_assignee(db_session, card, ada)

    await db_session.execute(delete(Card).where(Card.id == doomed.id))
    assert await pairs(db_session) == {(kept.id, ada.id), (in_other_list.id, ada.id)}

    await db_session.execute(delete(List).where(List.id == other_list.id))
    assert await pairs(db_session) == {(kept.id, ada.id)}


async def test_deleting_a_user_removes_their_assignments_but_not_the_card(
    db_session: AsyncSession,
) -> None:
    owner = await make_user(db_session, "owner@example.com")
    leaving = await make_user(db_session, "leaving@example.com")
    card = await make_card(
        db_session, await make_list(db_session, await make_board(db_session, owner))
    )
    await make_assignee(db_session, card, owner)
    await make_assignee(db_session, card, leaving)

    await db_session.execute(delete(User).where(User.id == leaving.id))

    assert await pairs(db_session) == {(card.id, owner.id)}

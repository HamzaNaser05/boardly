"""Database queries for cards.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card


async def get_last_position(session: AsyncSession, list_id: uuid.UUID) -> Decimal | None:
    """The highest position among the cards of this list, or None if it has no cards."""
    return await session.scalar(select(func.max(Card.position)).where(Card.list_id == list_id))


async def add_card(
    session: AsyncSession,
    *,
    list_id: uuid.UUID,
    board_id: uuid.UUID,
    title: str,
    position: Decimal,
) -> Card:
    """Add a card. flush() runs the INSERT now, so the card gets its id, version and dates."""
    card = Card(list_id=list_id, board_id=board_id, title=title, position=position)
    session.add(card)
    await session.flush()
    # The database filled in the version and the timestamps: read them before returning.
    await session.refresh(card)
    return card


async def get_cards(session: AsyncSession, board_id: uuid.UUID) -> list[Card]:
    """All the cards of this board, in order. The id breaks a tie between equal positions."""
    cards = await session.scalars(
        select(Card).where(Card.board_id == board_id).order_by(Card.position, Card.id)
    )
    return list(cards)


async def get_card(
    session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID, *, reload: bool = False
) -> Card | None:
    """Return the card with this ID, but only if it belongs to this board, or None.

    Asking for both IDs matters: the permission check only looked at the board, so a card of
    another board must look like a card that does not exist.
    reload=True reads the row again, even if this session already holds the card.
    """
    query = select(Card).where(Card.id == card_id, Card.board_id == board_id)
    if reload:
        query = query.execution_options(populate_existing=True)
    return await session.scalar(query)


async def update_card_if_version_matches(
    session: AsyncSession,
    *,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    version: int,
    values: dict[str, Any],
) -> Card | None:
    """Change the card and add 1 to its version, but only if its version is still `version`.

    This is ONE statement: UPDATE ... WHERE id = ... AND version = ... The database checks the
    version and writes in the same step, so when two people save at the same moment, only one
    of them matches. (Reading the version first and writing after would let both through.)
    Returns the updated card, or None if no card matched (a stale version, or a deleted card).
    """
    result = await session.execute(
        update(Card)
        .where(Card.id == card_id, Card.board_id == board_id, Card.version == version)
        .values(**values, version=Card.version + 1)
        .returning(Card)
        # Fill the card we may already hold in this session with the new values.
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def delete_card(session: AsyncSession, card: Card) -> None:
    """Delete the card."""
    await session.delete(card)
    await session.flush()

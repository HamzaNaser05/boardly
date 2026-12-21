"""Database queries for cards.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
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


async def get_card(session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID) -> Card | None:
    """Return the card with this ID, but only if it belongs to this board, or None.

    Asking for both IDs matters: the permission check only looked at the board, so a card of
    another board must look like a card that does not exist.
    """
    return await session.scalar(select(Card).where(Card.id == card_id, Card.board_id == board_id))

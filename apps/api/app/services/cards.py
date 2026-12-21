"""Business rules for cards (FR-CRD-01, FR-CRD-03)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.positions import position_after
from app.models.card import Card
from app.repositories import cards as cards_repo
from app.schemas.card import CardCreate
from app.services.boards import get_board
from app.services.lists import get_list


async def create_card(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID, data: CardCreate
) -> Card:
    """Add a card at the end of a list (FR-CRD-01).

    The server chooses the position and the board: a client never does. The permission check
    has already run, but only for the board in the URL.
    """
    # 404 if the list does not exist or belongs to another board.
    list_ = await get_list(session, board_id, list_id)

    last_position = await cards_repo.get_last_position(session, list_.id)
    card = await cards_repo.add_card(
        session,
        list_id=list_.id,
        # Copied from the list, so the card and its list always agree (the database checks too).
        board_id=list_.board_id,
        title=data.title,
        position=position_after(last_position),
    )
    await session.commit()
    return card


async def get_cards(session: AsyncSession, board_id: uuid.UUID) -> list[Card]:
    """All the cards of a board, in order. The board must exist (404 otherwise)."""
    await get_board(session, board_id)
    return await cards_repo.get_cards(session, board_id)


async def get_card(session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID) -> Card:
    """Return the card, or answer 404 (FR-CRD-03).

    The same answer for a card that does not exist and for a card of another board.
    """
    card = await cards_repo.get_card(session, board_id, card_id)
    if card is None:
        raise NotFoundError("Card not found.")
    return card

"""Business rules for cards (FR-CRD-01, FR-CRD-03 to FR-CRD-05, FR-CRD-07, FR-CRD-08)."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.positions import position_after
from app.models.card import Card
from app.repositories import cards as cards_repo
from app.schemas.card import CardCreate, CardUpdate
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


async def get_card(
    session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID, *, reload: bool = False
) -> Card:
    """Return the card, or answer 404 (FR-CRD-03).

    The same answer for a card that does not exist and for a card of another board.
    """
    card = await cards_repo.get_card(session, board_id, card_id, reload=reload)
    if card is None:
        raise NotFoundError("Card not found.")
    return card


async def update_card(
    session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID, data: CardUpdate
) -> Card:
    """Change the title, description and/or due date of a card (FR-CRD-04, FR-CRD-05).

    The client sends the version it saw. If the card has changed since, nothing is saved and
    the answer is 409 (FR-CRD-08).
    """
    # 404 first, so a missing card is not mistaken for a stale version.
    await get_card(session, board_id, card_id)

    # Only the fields the client sent. null means "clear it" for the description and the due date.
    values: dict[str, Any] = {}
    if "title" in data.model_fields_set:
        values["title"] = data.title
    if "description" in data.model_fields_set:
        # An empty description (only spaces) means "no description".
        values["description"] = data.description or None
    if "due_date" in data.model_fields_set:
        values["due_date"] = data.due_date

    card = await cards_repo.update_card_if_version_matches(
        session, board_id=board_id, card_id=card_id, version=data.version, values=values
    )
    if card is None:
        # Someone saved first (or deleted the card a moment ago: then this is a 404).
        current = await get_card(session, board_id, card_id, reload=True)
        raise ConflictError(
            "The card was changed by someone else. Reload it and try again.",
            details={"current_version": current.version},
        )
    await session.commit()
    return card


async def delete_card(session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID) -> None:
    """Delete a card (FR-CRD-07).

    Its assignees and comments will be deleted by the database once those tables exist.
    """
    card = await get_card(session, board_id, card_id)
    await cards_repo.delete_card(session, card)
    await session.commit()

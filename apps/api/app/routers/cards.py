"""Card endpoints: add a card, read the cards of a board, read one card
(FR-CRD-01, FR-CRD-03, FR-BRD-05).

They live under the board, so the {board_id} in the URL lets require_board_permission work.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import require_board_permission
from app.core.permissions import PermissionKey
from app.models.user import User
from app.schemas.card import CardCreate, CardRead
from app.services import cards as cards_service

router = APIRouter(prefix="/boards/{board_id}", tags=["cards"])

# Each one is a user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanCreateCard = Annotated[User, Depends(require_board_permission(PermissionKey.CARD_CREATE))]


@router.post("/lists/{list_id}/cards", status_code=status.HTTP_201_CREATED)
async def create_card(
    board_id: uuid.UUID, list_id: uuid.UUID, data: CardCreate, _: CanCreateCard, session: SessionDep
) -> CardRead:
    """Add a card at the end of a list. Editor, Admin, Owner or Super Admin (FR-CRD-01)."""
    card = await cards_service.create_card(session, board_id, list_id, data)
    return CardRead.model_validate(card)


@router.get("/cards")
async def read_cards(board_id: uuid.UUID, _: CanViewBoard, session: SessionDep) -> list[CardRead]:
    """All the cards of a board, in order. The client groups them by `list_id`."""
    cards = await cards_service.get_cards(session, board_id)
    return [CardRead.model_validate(card) for card in cards]


@router.get("/cards/{card_id}")
async def read_card(
    board_id: uuid.UUID, card_id: uuid.UUID, _: CanViewBoard, session: SessionDep
) -> CardRead:
    """One card, for the card modal (FR-CRD-03). A card of another board gets 404."""
    card = await cards_service.get_card(session, board_id, card_id)
    return CardRead.model_validate(card)

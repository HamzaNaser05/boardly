"""Card endpoints: add, read, edit, move, delete, assign and unassign (FR-CRD-01 to FR-CRD-08,
FR-RT-01, FR-BRD-05).

They live under the board, so the {board_id} in the URL lets require_board_permission work.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import require_board_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.card import CardCreate, CardMove, CardRead, CardUpdate
from app.services import cards as cards_service

router = APIRouter(prefix="/boards/{board_id}", tags=["cards"])

# Each one is a user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanCreateCard = Annotated[User, Depends(require_board_permission(PermissionKey.CARD_CREATE))]
CanUpdateCard = Annotated[User, Depends(require_board_permission(PermissionKey.CARD_UPDATE))]
CanDeleteCard = Annotated[User, Depends(require_board_permission(PermissionKey.CARD_DELETE))]


@router.post("/lists/{list_id}/cards", status_code=status.HTTP_201_CREATED)
async def create_card(
    board_id: uuid.UUID,
    list_id: uuid.UUID,
    data: CardCreate,
    actor: CanCreateCard,
    session: SessionDep,
    redis: RedisDep,
) -> CardRead:
    """Add a card at the end of a list. Editor, Admin, Owner or Super Admin (FR-CRD-01)."""
    card = await cards_service.create_card(session, redis, actor, board_id, list_id, data)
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


@router.patch("/cards/{card_id}")
async def update_card(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CardUpdate,
    actor: CanUpdateCard,
    session: SessionDep,
    redis: RedisDep,
) -> CardRead:
    """Edit a card. Editor, Admin, Owner or Super Admin. A stale version gets 409 (FR-CRD-08)."""
    card = await cards_service.update_card(session, redis, actor, board_id, card_id, data)
    return CardRead.model_validate(card)


@router.post("/cards/{card_id}/move")
async def move_card(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CardMove,
    actor: CanUpdateCard,
    session: SessionDep,
    redis: RedisDep,
) -> CardRead:
    """Move a card in its list or to another list of the board (FR-RT-01, FR-RT-06).

    Editor, Admin, Owner or Super Admin. 409 if the version is stale, or if the card to go
    after is no longer in the target list.
    """
    card = await cards_service.move_card(session, redis, actor, board_id, card_id, data)
    return CardRead.model_validate(card)


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_card(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    actor: CanDeleteCard,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Delete a card. Admin, Owner or Super Admin (FR-CRD-07).

    The "are you sure?" step is in the web app. The API deletes at once.
    """
    await cards_service.delete_card(session, redis, actor, board_id, card_id)


@router.put("/cards/{card_id}/assignees/{user_id}")
async def assign_user(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
    actor: CanUpdateCard,
    session: SessionDep,
    redis: RedisDep,
) -> CardRead:
    """Assign a board member to a card. Editor, Admin, Owner or Super Admin (FR-CRD-06).

    PUT, because repeating it gives the same result.
    """
    card = await cards_service.assign_user(session, redis, actor, board_id, card_id, user_id)
    return CardRead.model_validate(card)


@router.delete("/cards/{card_id}/assignees/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unassign_user(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
    actor: CanUpdateCard,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Remove a user from a card. Editor, Admin, Owner or Super Admin (FR-CRD-06)."""
    await cards_service.unassign_user(session, redis, actor, board_id, card_id, user_id)

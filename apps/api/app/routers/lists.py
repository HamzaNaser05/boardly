"""List endpoints: add a list and read a board's lists (FR-LST-01, FR-BRD-05).

They live under the board, so the {board_id} in the URL lets require_board_permission work.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import require_board_permission
from app.core.permissions import PermissionKey
from app.models.user import User
from app.schemas.list import ListCreate, ListRead
from app.services import lists as lists_service

router = APIRouter(prefix="/boards/{board_id}/lists", tags=["lists"])

# Each one is a user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanCreateList = Annotated[User, Depends(require_board_permission(PermissionKey.LIST_CREATE))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_list(
    board_id: uuid.UUID, data: ListCreate, _: CanCreateList, session: SessionDep
) -> ListRead:
    """Add a list at the end of the board. Editor, Admin, Owner or Super Admin (FR-LST-01)."""
    list_ = await lists_service.create_list(session, board_id, data)
    return ListRead.model_validate(list_)


@router.get("")
async def read_lists(board_id: uuid.UUID, _: CanViewBoard, session: SessionDep) -> list[ListRead]:
    """The lists of a board, in order. A user who cannot see the board gets 404."""
    lists = await lists_service.get_lists(session, board_id)
    return [ListRead.model_validate(list_) for list_ in lists]

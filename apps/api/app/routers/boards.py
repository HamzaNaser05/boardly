"""Board endpoints: create, list and read (FR-BRD-01, FR-BRD-02, FR-BRD-05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import CurrentUserDep, require_board_permission, require_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.board import BoardCreate, BoardListItem, BoardRead
from app.services import boards as boards_service

router = APIRouter(prefix="/boards", tags=["boards"])

# Each one is a user who passed the permission check. Add it as a parameter type.
CanCreateBoard = Annotated[User, Depends(require_permission(PermissionKey.BOARD_CREATE))]
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_board(
    data: BoardCreate, user: CanCreateBoard, session: SessionDep, redis: RedisDep
) -> BoardRead:
    """Create a board. The creator becomes its Owner."""
    board = await boards_service.create_board(session, redis, user, data)
    return BoardRead.model_validate(board)


@router.get("")
async def list_my_boards(user: CurrentUserDep, session: SessionDep) -> list[BoardListItem]:
    """The dashboard: the boards the user owns or is a member of, with their role on each.

    No permission key: it only ever shows the user's own boards.
    """
    return await boards_service.list_my_boards(session, user)


@router.get("/{board_id}")
async def read_board(board_id: uuid.UUID, _: CanViewBoard, session: SessionDep) -> BoardRead:
    """One board. A user who cannot see it gets 404, never 403 (FR-BRD-05)."""
    board = await boards_service.get_board(session, board_id)
    return BoardRead.model_validate(board)

"""Board endpoints: create, list, read, edit and delete (FR-BRD-01 to FR-BRD-05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import CurrentUserDep, require_board_permission, require_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.board import BoardCreate, BoardDetail, BoardListItem, BoardRead, BoardUpdate
from app.schemas.board_view import BoardView
from app.services import boards as boards_service
from app.services.board_view import get_shared_board_view
from app.services.permissions import get_user_permissions

router = APIRouter(prefix="/boards", tags=["boards"])

# Each one is a user who passed the permission check. Add it as a parameter type.
CanCreateBoard = Annotated[User, Depends(require_permission(PermissionKey.BOARD_CREATE))]
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanUpdateBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_UPDATE))]
CanDeleteBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_DELETE))]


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
async def read_board(
    board_id: uuid.UUID, user: CanViewBoard, session: SessionDep, redis: RedisDep
) -> BoardDetail:
    """One board, with the user's permissions on it.

    A user who cannot see the board gets 404, never 403 (FR-BRD-05).
    """
    board = await boards_service.get_board(session, board_id)
    # The permission check has just saved these in Redis, so this is a quick read.
    permissions = await get_user_permissions(session, redis, user.id, board_id)
    return BoardDetail(
        **BoardRead.model_validate(board).model_dump(),
        # A set has no order. Sorted, the same user always gets the same answer.
        permissions=sorted(permissions),
    )


@router.get("/{board_id}/view")
async def read_board_view(
    board_id: uuid.UUID, user: CanViewBoard, session: SessionDep, redis: RedisDep
) -> BoardView:
    """The whole board in one call: its lists, cards and members too (NFR-PERF-04).

    The answer comes from Redis if nothing changed since somebody last opened the board.
    """
    shared = await get_shared_board_view(session, redis, board_id)
    # Not in the shared copy: these are different for every user.
    permissions = await get_user_permissions(session, redis, user.id, board_id)
    return BoardView(
        board=BoardDetail(**shared.board.model_dump(), permissions=sorted(permissions)),
        lists=shared.lists,
        cards=shared.cards,
        members=shared.members,
    )


@router.patch("/{board_id}")
async def update_board(
    board_id: uuid.UUID,
    data: BoardUpdate,
    actor: CanUpdateBoard,
    session: SessionDep,
    redis: RedisDep,
) -> BoardRead:
    """Edit the title and/or description. Admin, Owner or Super Admin (FR-BRD-03)."""
    board = await boards_service.update_board(session, redis, actor, board_id, data)
    return BoardRead.model_validate(board)


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_board(
    board_id: uuid.UUID, actor: CanDeleteBoard, session: SessionDep, redis: RedisDep
) -> None:
    """Delete the board. Only the Owner or a Super Admin (FR-BRD-04).

    The "are you sure?" step is in the web app. The API only deletes.
    """
    await boards_service.delete_board(session, redis, actor, board_id)

"""List endpoints: add, read, rename, move and delete (FR-LST-01 to FR-LST-04, FR-BRD-05).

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
from app.schemas.list import ListCreate, ListMove, ListRead, ListUpdate
from app.services import lists as lists_service

router = APIRouter(prefix="/boards/{board_id}/lists", tags=["lists"])

# Each one is a user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanCreateList = Annotated[User, Depends(require_board_permission(PermissionKey.LIST_CREATE))]
CanUpdateList = Annotated[User, Depends(require_board_permission(PermissionKey.LIST_UPDATE))]
CanDeleteList = Annotated[User, Depends(require_board_permission(PermissionKey.LIST_DELETE))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_list(
    board_id: uuid.UUID,
    data: ListCreate,
    actor: CanCreateList,
    session: SessionDep,
    redis: RedisDep,
) -> ListRead:
    """Add a list at the end of the board. Editor, Admin, Owner or Super Admin (FR-LST-01)."""
    list_ = await lists_service.create_list(session, redis, actor, board_id, data)
    return ListRead.model_validate(list_)


@router.get("")
async def read_lists(board_id: uuid.UUID, _: CanViewBoard, session: SessionDep) -> list[ListRead]:
    """The lists of a board, in order. A user who cannot see the board gets 404."""
    lists = await lists_service.get_lists(session, board_id)
    return [ListRead.model_validate(list_) for list_ in lists]


@router.patch("/{list_id}")
async def rename_list(
    board_id: uuid.UUID,
    list_id: uuid.UUID,
    data: ListUpdate,
    actor: CanUpdateList,
    session: SessionDep,
    redis: RedisDep,
) -> ListRead:
    """Rename a list. Editor, Admin, Owner or Super Admin (FR-LST-02)."""
    list_ = await lists_service.rename_list(session, redis, actor, board_id, list_id, data)
    return ListRead.model_validate(list_)


@router.post("/{list_id}/move")
async def move_list(
    board_id: uuid.UUID,
    list_id: uuid.UUID,
    data: ListMove,
    actor: CanUpdateList,
    session: SessionDep,
    redis: RedisDep,
) -> ListRead:
    """Reorder the lists. Editor, Admin, Owner or Super Admin (FR-LST-04).

    409 if the list to go after is no longer on the board.
    """
    list_ = await lists_service.move_list(session, redis, actor, board_id, list_id, data)
    return ListRead.model_validate(list_)


@router.delete("/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_list(
    board_id: uuid.UUID,
    list_id: uuid.UUID,
    actor: CanDeleteList,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Delete a list. Admin, Owner or Super Admin (FR-LST-03).

    The "are you sure?" step is in the web app. The API deletes at once.
    """
    await lists_service.delete_list(session, redis, actor, board_id, list_id)

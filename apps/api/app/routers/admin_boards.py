"""Admin endpoint for the list of every board (FR-ADM-10).

Like the other admin pages, only system groups count, and a missing permission gives 403. So a
member of a board, who has `board.view` only on that board, cannot read this list.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.database import SessionDep
from app.core.dependencies import require_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.admin_board import AdminBoardPage
from app.services import admin_boards as admin_boards_service

SEARCH_MAX_LENGTH = 100

router = APIRouter(prefix="/admin/boards", tags=["admin"])

# A user who passed the permission check.
CanViewAllBoards = Annotated[User, Depends(require_permission(PermissionKey.BOARD_VIEW))]


@router.get("")
async def read_boards(
    actor: CanViewAllBoards,
    session: SessionDep,
    redis: RedisDep,
    search: Annotated[str | None, Query(max_length=SEARCH_MAX_LENGTH)] = None,
    before: uuid.UUID | None = None,
) -> AdminBoardPage:
    """Every board with its Owner, newest first. Super Admin or Auditor.

    `search` looks in the title and the name of the Owner, and in their email if the user may see
    users. For older boards, send the last board ID as `before`.
    """
    return await admin_boards_service.get_boards(
        session, redis, actor, search=search, before_id=before
    )

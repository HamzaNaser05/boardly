"""Board member endpoints: read the members (FR-CRD-06). Managing members comes in M5."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.database import SessionDep
from app.core.dependencies import require_board_permission
from app.core.permissions import PermissionKey
from app.models.user import User
from app.schemas.member import MemberRead
from app.services import members as members_service

router = APIRouter(prefix="/boards/{board_id}/members", tags=["members"])

# A user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]


@router.get("")
async def read_members(
    board_id: uuid.UUID, _: CanViewBoard, session: SessionDep
) -> list[MemberRead]:
    """The members of a board with their roles. A user who cannot see the board gets 404."""
    return await members_service.get_members(session, board_id)

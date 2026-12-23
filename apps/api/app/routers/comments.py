"""Comment endpoints: add, read, edit and delete (FR-CMT-01 to FR-CMT-04).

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
from app.schemas.comment import CommentCreate, CommentPage, CommentRead, CommentUpdate
from app.services import comments as comments_service

router = APIRouter(prefix="/boards/{board_id}/cards/{card_id}/comments", tags=["comments"])

# Each one is a user who passed the permission check on this board.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanComment = Annotated[User, Depends(require_board_permission(PermissionKey.COMMENT_CREATE))]
CanEditOwn = Annotated[User, Depends(require_board_permission(PermissionKey.COMMENT_UPDATE_OWN))]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_comment(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CommentCreate,
    actor: CanComment,
    session: SessionDep,
    redis: RedisDep,
) -> CommentRead:
    """Add a comment to a card. Editor, Admin, Owner or Super Admin (FR-CMT-01)."""
    comment = await comments_service.create_comment(session, redis, actor, board_id, card_id, data)
    return CommentRead.model_validate(comment)


@router.get("")
async def read_comments(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    _: CanViewBoard,
    session: SessionDep,
    before: uuid.UUID | None = None,
) -> CommentPage:
    """The newest comments of a card. For older ones, send the last comment ID as `before`."""
    return await comments_service.get_comments(session, board_id, card_id, before)


@router.patch("/{comment_id}")
async def update_comment(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    comment_id: uuid.UUID,
    data: CommentUpdate,
    actor: CanEditOwn,
    session: SessionDep,
    redis: RedisDep,
) -> CommentRead:
    """Edit your own comment. Nobody can edit someone else's (FR-CMT-03)."""
    comment = await comments_service.update_comment(
        session, redis, actor, board_id, card_id, comment_id, data
    )
    return CommentRead.model_validate(comment)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    comment_id: uuid.UUID,
    # Two different permissions allow this (delete_own, delete_any), and which one is needed
    # depends on who wrote the comment. So the service checks them, once it has the comment.
    actor: CanViewBoard,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Delete your own comment, or anyone's as an Admin, Owner or Super Admin (FR-CMT-03)."""
    await comments_service.delete_comment(session, redis, actor, board_id, card_id, comment_id)

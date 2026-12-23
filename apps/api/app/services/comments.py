"""Business rules for comments (FR-CMT-01 to FR-CMT-04)."""

import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.models.comment import Comment
from app.models.user import User
from app.repositories import comments as comments_repo
from app.schemas.comment import CommentCreate, CommentPage, CommentRead, CommentUpdate
from app.services.activity import log_activity
from app.services.cards import get_card
from app.services.events import publish_event
from app.services.permissions import get_user_permissions

COMMENTS_PER_PAGE = 20


async def create_comment(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    data: CommentCreate,
) -> Comment:
    """Add a comment to a card (FR-CMT-01). The author is always the logged-in user."""
    # 404 if the card does not exist or belongs to another board.
    card = await get_card(session, board_id, card_id)
    comment = await comments_repo.add_comment(
        session, card_id=card.id, author_id=actor.id, body=data.body
    )
    await log_activity(
        session,
        ActivityEvent.COMMENT_CREATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "comment_id": comment.id},
    )
    await session.commit()
    await publish_event(
        redis,
        ActivityEvent.COMMENT_CREATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "comment": CommentRead.model_validate(comment)},
    )
    return comment


async def get_comments(
    session: AsyncSession, board_id: uuid.UUID, card_id: uuid.UUID, before_id: uuid.UUID | None
) -> CommentPage:
    """One page of comments, newest first (FR-CMT-02, FR-CMT-04).

    `before_id` is the last comment the client already has. A page number would not work: a
    new comment pushes the others down, so the next page would repeat one.
    """
    card = await get_card(session, board_id, card_id)
    before = await get_comment(session, card.id, before_id) if before_id else None
    # Ask for one more than we send: if it is there, there is another page.
    found = await comments_repo.get_comments(
        session, card.id, before=before, limit=COMMENTS_PER_PAGE + 1
    )
    return CommentPage(
        comments=[CommentRead.model_validate(comment) for comment in found[:COMMENTS_PER_PAGE]],
        has_more=len(found) > COMMENTS_PER_PAGE,
    )


async def get_comment(session: AsyncSession, card_id: uuid.UUID, comment_id: uuid.UUID) -> Comment:
    """Return the comment, or answer 404. A comment of another card gets the same answer."""
    comment = await comments_repo.get_comment(session, card_id, comment_id)
    if comment is None:
        raise NotFoundError("Comment not found.")
    return comment


async def update_comment(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    comment_id: uuid.UUID,
    data: CommentUpdate,
) -> Comment:
    """Change the text of your own comment (FR-CMT-03).

    Only the author can, not even a Super Admin: the new words would show the author's name.
    """
    card = await get_card(session, board_id, card_id)
    comment = await get_comment(session, card.id, comment_id)
    if comment.author_id != actor.id:
        raise ForbiddenError("You can only edit your own comments.")

    updated = await comments_repo.update_body(session, comment_id, data.body)
    if updated is None:
        # Someone deleted it a moment ago.
        raise NotFoundError("Comment not found.")
    await log_activity(
        session,
        ActivityEvent.COMMENT_UPDATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "comment_id": comment_id},
    )
    await session.commit()
    await publish_event(
        redis,
        ActivityEvent.COMMENT_UPDATED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"card_id": card_id, "comment_id": comment_id, "body": updated.body},
    )
    return updated


async def delete_comment(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    card_id: uuid.UUID,
    comment_id: uuid.UUID,
) -> None:
    """Delete your own comment, or anyone's with `comment.delete_any` (FR-CMT-03)."""
    card = await get_card(session, board_id, card_id)
    comment = await get_comment(session, card.id, comment_id)

    permissions = await get_user_permissions(session, redis, actor.id, board_id)
    is_own = comment.author_id == actor.id
    may_delete_own = is_own and PermissionKey.COMMENT_DELETE_OWN in permissions
    if not may_delete_own and PermissionKey.COMMENT_DELETE_ANY not in permissions:
        raise ForbiddenError("You do not have permission to delete this comment.")

    await comments_repo.delete_comment(session, comment)
    payload = {"card_id": card_id, "comment_id": comment_id}
    await log_activity(
        session,
        ActivityEvent.COMMENT_DELETED,
        board_id=board_id,
        actor_id=actor.id,
        payload=payload,
    )
    await session.commit()
    await publish_event(
        redis, ActivityEvent.COMMENT_DELETED, board_id=board_id, actor_id=actor.id, payload=payload
    )

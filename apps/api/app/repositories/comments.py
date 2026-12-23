"""Database queries for comments.

Like every repository, these functions never commit: the service decides when.
"""

import uuid

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.comment import Comment


async def add_comment(
    session: AsyncSession, *, card_id: uuid.UUID, author_id: uuid.UUID, body: str
) -> Comment:
    """Add a comment. flush() runs the INSERT now, so the comment gets its id and date."""
    comment = Comment(card_id=card_id, author_id=author_id, body=body)
    session.add(comment)
    await session.flush()
    # Read what the database filled in, and the author.
    await session.refresh(comment)
    return comment


async def get_comments(
    session: AsyncSession, card_id: uuid.UUID, *, before: Comment | None, limit: int
) -> list[Comment]:
    """The newest comments of this card, or the newest ones older than `before`."""
    query = select(Comment).where(Comment.card_id == card_id)
    if before is not None:
        # Compares the time first, and the ID only if the times are equal: the same order as
        # below, so nothing is skipped or repeated.
        query = query.where(
            tuple_(Comment.created_at, Comment.id) < tuple_(before.created_at, before.id)
        )
    comments = await session.scalars(
        query.order_by(Comment.created_at.desc(), Comment.id.desc()).limit(limit)
    )
    return list(comments)


async def get_comment(
    session: AsyncSession, card_id: uuid.UUID, comment_id: uuid.UUID
) -> Comment | None:
    """Return the comment with this ID, but only if it is on this card, or None."""
    return await session.scalar(
        select(Comment).where(Comment.id == comment_id, Comment.card_id == card_id)
    )


async def update_body(session: AsyncSession, comment_id: uuid.UUID, body: str) -> Comment | None:
    """Save the new text and the time of the edit. None if the comment was just deleted."""
    result = await session.execute(
        update(Comment)
        .where(Comment.id == comment_id)
        .values(body=body, edited_at=func.now())
        .returning(Comment)
        # Fill the comment we already hold in this session with the new values.
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def delete_comment(session: AsyncSession, comment: Comment) -> None:
    """Delete the comment."""
    await session.delete(comment)
    await session.flush()

"""Database queries for who is assigned to which card.

Like every repository, these functions never commit: the service decides when.
"""

import uuid

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card_assignee import CardAssignee


async def add_assignee(session: AsyncSession, *, card_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Assign the user to the card. Does nothing if they are already assigned.

    ON CONFLICT DO NOTHING lets the database decide, so two equal requests at the same moment
    both succeed instead of one failing on the primary key.
    """
    await session.execute(
        insert(CardAssignee).values(card_id=card_id, user_id=user_id).on_conflict_do_nothing()
    )


async def remove_assignee(session: AsyncSession, *, card_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Unassign the user from the card. Does nothing if they are not assigned."""
    await session.execute(
        delete(CardAssignee).where(CardAssignee.card_id == card_id, CardAssignee.user_id == user_id)
    )

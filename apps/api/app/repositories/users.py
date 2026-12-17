"""Database queries for users. Only repositories talk to the database.

These functions never commit: the service that calls them decides when the work is
complete and commits once, so several changes are saved together or not at all.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def create_user(
    session: AsyncSession, *, email: str, password_hash: str, display_name: str
) -> User:
    """Add a new user and send the INSERT to the database.

    flush() runs the INSERT now (without committing), so PostgreSQL fills in the id,
    defaults and timestamps, and a duplicate email fails here with an IntegrityError.
    """
    user = User(email=email, password_hash=password_hash, display_name=display_name)
    session.add(user)
    await session.flush()
    return user


async def get_user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Return the user with this ID, or None."""
    return await session.get(User, user_id)


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    """Return the user with this email, or None. Upper/lower case does not matter (citext)."""
    return await session.scalar(select(User).where(User.email == email))

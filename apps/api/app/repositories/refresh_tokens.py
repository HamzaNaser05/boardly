"""Database queries for refresh tokens. Only repositories talk to the database.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


async def create_refresh_token(
    session: AsyncSession, *, user_id: uuid.UUID, token_hash: str, expires_at: datetime
) -> RefreshToken:
    """Add a new refresh token row. flush() runs the INSERT now, so the row gets its id."""
    refresh_token = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    session.add(refresh_token)
    await session.flush()
    return refresh_token


async def get_refresh_token_for_update(
    session: AsyncSession, token_hash: str
) -> RefreshToken | None:
    """Find a token by its hash and lock its row until the transaction ends.

    SELECT ... FOR UPDATE: if another request already locked this row, we wait until
    it commits, then read the row as that request left it. So when two refreshes
    with the same token arrive at the same moment, the second one sees the token
    already used and cannot get new tokens too.
    """
    return await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )


async def revoke_all_user_tokens(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """Revoke every token of this user that is not revoked yet, in one UPDATE."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )

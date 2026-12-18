"""The refresh_tokens table: one row per refresh token ever given out (see docs/data-model.md).

Rows are kept after use, so we can tell when an old token comes back: a sign that it
was stolen (NFR-SEC-03).
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # When the user is deleted, PostgreSQL deletes their tokens too (ON DELETE CASCADE).
    # Indexed, because we look up "all tokens of this user" to revoke them.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    # SHA-256 of the token. The token itself is never stored. Unique, and the unique
    # rule also gives the index we use to find a token by its hash.
    token_hash: Mapped[str] = mapped_column(Text, unique=True)

    expires_at: Mapped[datetime]

    # Null while the token can still be used. Set when it is used (rotated), at
    # log-out, or when all the user's tokens are revoked.
    revoked_at: Mapped[datetime | None]

    # The token that replaced this one when it was used. If that row is ever deleted
    # (e.g. a future clean-up of old tokens), this becomes null instead of blocking it.
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id", ondelete="SET NULL")
    )

    # Tokens never change after creation except for revoking, so no updated_at.
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

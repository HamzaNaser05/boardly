"""The users table: one row per account (see docs/data-model.md)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import String, Text, false, func, text, true
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

DISPLAY_NAME_MAX_LENGTH = 100


class User(TimestampMixin, Base):
    __tablename__ = "users"

    # PostgreSQL makes the ID, so every row gets one, even rows added by a script.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # citext: text that ignores upper/lower case, so "A@x.com" and "a@x.com" are the
    # same email. The unique constraint then blocks both (FR-AUTH-02).
    email: Mapped[str] = mapped_column(CITEXT, unique=True)

    # Only the hash, never the password itself (NFR-SEC-01).
    password_hash: Mapped[str] = mapped_column(Text)

    display_name: Mapped[str] = mapped_column(String(DISPLAY_NAME_MAX_LENGTH))

    # Email verification (FR-AUTH-07, FR-AUTH-09).
    is_verified: Mapped[bool] = mapped_column(server_default=false())
    verified_at: Mapped[datetime | None]

    # A Super Admin can deactivate an account.
    is_active: Mapped[bool] = mapped_column(server_default=true())

    # Preferences as one JSON object (FR-SET-01). Only the keys the user changed are stored;
    # app/schemas/settings.py checks it and gives the defaults.
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

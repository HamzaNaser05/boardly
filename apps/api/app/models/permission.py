"""The permissions table: one row per action a user can be allowed to do
(see docs/data-model.md and docs/permissions.md).

The rows are filled from the Python permissions enum by the seed (a later PR).
"""

import uuid

from sqlalchemy import String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

PERMISSION_KEY_MAX_LENGTH = 60


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # The name the code checks, e.g. "card.delete". Unique, and the unique rule also gives
    # the index we use to find a permission by its key.
    key: Mapped[str] = mapped_column(String(PERMISSION_KEY_MAX_LENGTH), unique=True)

    description: Mapped[str] = mapped_column(Text)

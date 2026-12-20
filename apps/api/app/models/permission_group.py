"""Permission groups (roles) and which permissions each one has
(see docs/data-model.md and docs/permissions.md)."""

import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

GROUP_KEY_MAX_LENGTH = 60
GROUP_NAME_MAX_LENGTH = 100


class GroupScope(enum.StrEnum):
    """Where a group applies: everywhere (system) or on one board (board)."""

    SYSTEM = "system"
    BOARD = "board"


class PermissionGroup(TimestampMixin, Base):
    __tablename__ = "permission_groups"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # The name the code uses, e.g. "board_editor". Unique.
    key: Mapped[str] = mapped_column(String(GROUP_KEY_MAX_LENGTH), unique=True)

    # The name shown on screen, e.g. "Editor".
    name: Mapped[str] = mapped_column(String(GROUP_NAME_MAX_LENGTH))

    # A PostgreSQL enum type called "group_scope". By default SQLAlchemy stores the Python
    # names (SYSTEM), so values_callable makes it store the values ("system") instead.
    scope: Mapped[GroupScope] = mapped_column(
        Enum(GroupScope, name="group_scope", values_callable=lambda scope: [s.value for s in scope])
    )

    # The seven groups from the seed. They cannot be deleted (FR-ADM-06).
    is_builtin: Mapped[bool] = mapped_column(server_default=false())

    # Who made a custom group. Null for the seeded groups, and null if that user is deleted
    # (the group stays).
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class PermissionGroupPermission(Base):
    """One row says "this group has this permission"."""

    __tablename__ = "permission_group_permissions"

    # Both columns together are the primary key, so a group cannot have the same permission
    # twice. Deleting a group, or a permission, deletes the rows that mention it.
    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("permission_groups.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )

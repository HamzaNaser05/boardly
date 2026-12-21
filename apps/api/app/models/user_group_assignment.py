"""Who has which group, and where (see docs/data-model.md and docs/permissions.md).

board_id empty means the group applies everywhere (a system group). Otherwise the user has
the group on that one board.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserGroupAssignment(Base):
    __tablename__ = "user_group_assignments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # When the user is deleted, PostgreSQL deletes their assignments too.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    # RESTRICT: a group that somebody still holds cannot be deleted. The service has to
    # remove the assignments first. Indexed, because we look up "who has this group"
    # (for example to make sure one Super Admin is always left).
    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("permission_groups.id", ondelete="RESTRICT"), index=True
    )

    # The board this group applies to. Empty (null) = system-wide.
    # When the board is deleted, PostgreSQL deletes its assignments too. (The services that
    # delete a board must clear the members' cached permissions, see docs/permissions.md.)
    # Indexed, because we look up "everyone on this board".
    board_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True
    )

    # Who gave the group. Null when it is automatic (the User group at sign-up, the Owner
    # group when a board is created), and null if that user is deleted.
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        # One role per user on a board. (Only for rows that have a board: in PostgreSQL
        # two NULLs count as different, so a plain unique rule would not cover system rows.)
        Index(
            "uq_user_group_assignments_user_id_board_id",
            "user_id",
            "board_id",
            unique=True,
            postgresql_where=text("board_id IS NOT NULL"),
        ),
        # The same system group only once per user.
        Index(
            "uq_user_group_assignments_user_id_group_id",
            "user_id",
            "group_id",
            unique=True,
            postgresql_where=text("board_id IS NULL"),
        ),
    )

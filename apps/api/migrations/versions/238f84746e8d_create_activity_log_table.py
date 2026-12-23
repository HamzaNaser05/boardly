"""Create the activity_log table.

Revision ID: 238f84746e8d
Revises: 727dbf4d334d
Create Date: 2026-12-23 12:47:20.687475

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- added the DROP of the enum type to downgrade(): Alembic does not drop it with the table,
- board_id has no foreign key on purpose: the log stays when its board is deleted,
- deleting a user keeps their rows and empties actor_id (SET NULL),
- a new event later needs a migration with ALTER TYPE activity_event ADD VALUE: autogenerate
  does not notice it (the tests do),
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "238f84746e8d"
down_revision: str | Sequence[str] | None = "727dbf4d334d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_log",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column(
            "event",
            sa.Enum(
                "board.updated",
                "board.deleted",
                "list.created",
                "list.updated",
                "list.moved",
                "list.deleted",
                "card.created",
                "card.updated",
                "card.moved",
                "card.deleted",
                "comment.created",
                "comment.updated",
                "comment.deleted",
                "member.added",
                "member.role_changed",
                "member.removed",
                "presence.joined",
                "presence.left",
                "group.created",
                "group.updated",
                "group.deleted",
                "group.assigned",
                "group.unassigned",
                name="activity_event",
            ),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_activity_log_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_log")),
    )
    op.create_index("ix_activity_log_created_at_id", "activity_log", ["created_at", "id"])
    op.create_index(
        "ix_activity_log_board_id_created_at_id", "activity_log", ["board_id", "created_at", "id"]
    )
    op.create_index(
        "ix_activity_log_actor_id_created_at_id", "activity_log", ["actor_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_index("ix_activity_log_actor_id_created_at_id", table_name="activity_log")
    op.drop_index("ix_activity_log_board_id_created_at_id", table_name="activity_log")
    op.drop_index("ix_activity_log_created_at_id", table_name="activity_log")
    op.drop_table("activity_log")
    # Alembic does not drop the enum type with the table.
    sa.Enum(name="activity_event").drop(op.get_bind(), checkfirst=False)

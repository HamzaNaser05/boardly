"""Create the lists table.

Revision ID: 70f46077b5f7
Revises: fe31ffd9d645
Create Date: 2026-12-21 15:47:48.867284

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- lists.board_id references boards with ON DELETE CASCADE: deleting a board deletes its
  lists (FR-BRD-04),
- lists.position is a Numeric with no size, so it keeps as many digits as a fractional
  position needs. It has no default: the server always calculates it,
- one index on (board_id, position) serves "the lists of this board, in order". It also
  covers a search by board_id alone, so there is no separate index on board_id,
- downgrade() drops the index first, then the table (the reverse order),
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "70f46077b5f7"
down_revision: str | Sequence[str] | None = "fe31ffd9d645"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lists",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("position", sa.Numeric(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_lists_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lists")),
    )
    op.create_index("ix_lists_board_id_position", "lists", ["board_id", "position"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_lists_board_id_position", table_name="lists")
    op.drop_table("lists")

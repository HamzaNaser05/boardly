"""Create the boards table.

Revision ID: fe31ffd9d645
Revises: 91c6e440b97c
Create Date: 2026-12-21 12:54:36.237566

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- boards.owner_id references users with ON DELETE RESTRICT on purpose: a user who still
  owns a board cannot be deleted. The service passes the board to another member first
  (FR-BRD-06). CASCADE would delete the board together with the user,
- Alembic also found the foreign key that was postponed in the permission tables migration:
  user_group_assignments.board_id -> boards.id with ON DELETE CASCADE, so deleting a board
  deletes its assignments. This is safe on an existing database: no code has written a
  board group assignment yet, so no row can point at a board that does not exist,
- downgrade() removes the foreign key first, then the index and the table (the reverse order),
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fe31ffd9d645"
down_revision: str | Sequence[str] | None = "91c6e440b97c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "boards",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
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
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_boards_owner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_boards")),
    )
    op.create_index(op.f("ix_boards_owner_id"), "boards", ["owner_id"], unique=False)

    op.create_foreign_key(
        op.f("fk_user_group_assignments_board_id_boards"),
        "user_group_assignments",
        "boards",
        ["board_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_user_group_assignments_board_id_boards"),
        "user_group_assignments",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_boards_owner_id"), table_name="boards")
    op.drop_table("boards")

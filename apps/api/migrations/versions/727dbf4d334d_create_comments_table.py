"""Create the comments table.

Revision ID: 727dbf4d334d
Revises: 5d5b20b1e707
Create Date: 2026-12-23 10:28:06.067751

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- deleting a card deletes its comments (CASCADE). Deleting a user keeps their comments and
  empties author_id (SET NULL),
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "727dbf4d334d"
down_revision: str | Sequence[str] | None = "5d5b20b1e707"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_comments_author_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_comments_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments")),
    )
    op.create_index(
        "ix_comments_card_id_created_at_id",
        "comments",
        ["card_id", "created_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_comments_card_id_created_at_id", table_name="comments")
    op.drop_table("comments")

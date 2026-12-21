"""Create the cards table.

Revision ID: c65f69bf2dc7
Revises: 70f46077b5f7
Create Date: 2026-12-21 21:40:14.751222

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- the unique constraint on lists (id, board_id) is created FIRST. Alembic wrote it after the
  cards table, but the foreign key of cards needs it to exist already. It adds no new rule
  (id is unique on its own), so it is safe on a database that already has lists. In
  downgrade() the order is reversed: the cards table goes first, then the constraint,
- cards has one foreign key, on the pair (list_id, board_id) -> lists (id, board_id), with
  ON DELETE CASCADE. The database refuses a card whose board is not the board of its list.
  Deleting a list deletes its cards (FR-LST-03), and deleting a board deletes its lists and
  so their cards (FR-BRD-04),
- cards.position is a Numeric with no size, like lists.position, and has no default: the
  server always calculates it,
- cards.version starts at 1 (server default) and is used for the stale-update check (409),
- ix_cards_list_id_position serves "the cards of this list, in order" and also a search by
  list_id alone. ix_cards_board_id serves "all the cards of this board",
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c65f69bf2dc7"
down_revision: str | Sequence[str] | None = "70f46077b5f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_lists_id_board_id", "lists", ["id", "board_id"])

    op.create_table(
        "cards",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("list_id", sa.Uuid(), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("position", sa.Numeric(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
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
            ["list_id", "board_id"],
            ["lists.id", "lists.board_id"],
            name=op.f("fk_cards_list_id_lists"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cards")),
    )
    op.create_index("ix_cards_board_id", "cards", ["board_id"], unique=False)
    op.create_index("ix_cards_list_id_position", "cards", ["list_id", "position"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cards_list_id_position", table_name="cards")
    op.drop_index("ix_cards_board_id", table_name="cards")
    op.drop_table("cards")
    op.drop_constraint("uq_lists_id_board_id", "lists", type_="unique")

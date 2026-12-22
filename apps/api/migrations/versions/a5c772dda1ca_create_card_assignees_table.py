"""Create the card_assignees table.

Revision ID: a5c772dda1ca
Revises: c65f69bf2dc7
Create Date: 2026-12-22 11:11:19.683504

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- the primary key is the pair (card_id, user_id), so a user is assigned to a card only once.
  It also serves "the assignees of this card",
- both foreign keys use ON DELETE CASCADE: deleting a card or a user removes the assignment,
- ix_card_assignees_user_id serves "the cards of this user" and the cascade from users,
- "only board members can be assigned" is not a database rule: the service checks it,
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a5c772dda1ca"
down_revision: str | Sequence[str] | None = "c65f69bf2dc7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "card_assignees",
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_card_assignees_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_card_assignees_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("card_id", "user_id", name=op.f("pk_card_assignees")),
    )
    op.create_index("ix_card_assignees_user_id", "card_assignees", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_card_assignees_user_id", table_name="card_assignees")
    op.drop_table("card_assignees")

"""Create the invitations table.

Revision ID: 5d5b20b1e707
Revises: a5c772dda1ca
Create Date: 2026-12-22 20:36:19.715595

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- added the DROP of the enum type to downgrade(): Alembic does not drop it with the table,
- uq_invitations_board_id_email_pending is a partial unique index: only one PENDING invitation
  for a board and an email, but any number of accepted and revoked ones,
- deleting a board deletes its invitations (CASCADE). Deleting a user keeps them and empties
  invited_by or accepted_by (SET NULL),
- the citext extension already exists: the users migration added it,
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "5d5b20b1e707"
down_revision: str | Sequence[str] | None = "a5c772dda1ca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("invited_by", sa.Uuid(), nullable=True),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "accepted", "revoked", name="invitation_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_by", sa.Uuid(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["accepted_by"],
            ["users.id"],
            name=op.f("fk_invitations_accepted_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_invitations_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["permission_groups.id"],
            name=op.f("fk_invitations_group_id_permission_groups"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name=op.f("fk_invitations_invited_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invitations_token_hash")),
    )
    op.create_index(op.f("ix_invitations_board_id"), "invitations", ["board_id"], unique=False)
    op.create_index(
        "uq_invitations_board_id_email_pending",
        "invitations",
        ["board_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_invitations_board_id_email_pending",
        table_name="invitations",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(op.f("ix_invitations_board_id"), table_name="invitations")
    op.drop_table("invitations")
    # Alembic does not drop the enum type with the table.
    sa.Enum(name="invitation_status").drop(op.get_bind(), checkfirst=False)

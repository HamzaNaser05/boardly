"""Create the permission tables.

Revision ID: 91c6e440b97c
Revises: 10cc604d87a3
Create Date: 2026-12-20 15:34:42.673126

Generated with `alembic revision --autogenerate`, then reviewed by hand:
- checked every foreign key: deleting a user deletes their assignments (CASCADE) and
  sets created_by / granted_by to null (SET NULL); deleting a group that somebody still
  holds is refused (RESTRICT); deleting a group or a permission deletes the rows in
  permission_group_permissions that mention it (CASCADE),
- user_group_assignments.board_id has NO foreign key on purpose: the boards table does not
  exist yet. The migration that creates boards (M3) adds the foreign key,
- the two unique rules on user_group_assignments are partial indexes (one for rows with a
  board, one for rows without), because two NULLs count as different in a plain unique rule,
- added the DROP TYPE to downgrade(): Alembic does not drop the group_scope enum type
  together with the table, so without it a downgrade followed by an upgrade would fail,
- tidied the layout; no change to what the database gets.

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "91c6e440b97c"
down_revision: str | Sequence[str] | None = "10cc604d87a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
        sa.UniqueConstraint("key", name=op.f("uq_permissions_key")),
    )

    op.create_table(
        "permission_groups",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("scope", sa.Enum("system", "board", name="group_scope"), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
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
            ["created_by"],
            ["users.id"],
            name=op.f("fk_permission_groups_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permission_groups")),
        sa.UniqueConstraint("key", name=op.f("uq_permission_groups_key")),
    )

    op.create_table(
        "permission_group_permissions",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["permission_groups.id"],
            name=op.f("fk_permission_group_permissions_group_id_permission_groups"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name=op.f("fk_permission_group_permissions_permission_id_permissions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "group_id", "permission_id", name=op.f("pk_permission_group_permissions")
        ),
    )

    op.create_table(
        "user_group_assignments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        # No foreign key yet: see the note at the top.
        sa.Column("board_id", sa.Uuid(), nullable=True),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"],
            ["users.id"],
            name=op.f("fk_user_group_assignments_granted_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["permission_groups.id"],
            name=op.f("fk_user_group_assignments_group_id_permission_groups"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_group_assignments_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_group_assignments")),
    )
    op.create_index(
        op.f("ix_user_group_assignments_board_id"),
        "user_group_assignments",
        ["board_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_group_assignments_group_id"),
        "user_group_assignments",
        ["group_id"],
        unique=False,
    )
    op.create_index(
        "uq_user_group_assignments_user_id_board_id",
        "user_group_assignments",
        ["user_id", "board_id"],
        unique=True,
        postgresql_where=sa.text("board_id IS NOT NULL"),
    )
    op.create_index(
        "uq_user_group_assignments_user_id_group_id",
        "user_group_assignments",
        ["user_id", "group_id"],
        unique=True,
        postgresql_where=sa.text("board_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_user_group_assignments_user_id_group_id",
        table_name="user_group_assignments",
        postgresql_where=sa.text("board_id IS NULL"),
    )
    op.drop_index(
        "uq_user_group_assignments_user_id_board_id",
        table_name="user_group_assignments",
        postgresql_where=sa.text("board_id IS NOT NULL"),
    )
    op.drop_index(op.f("ix_user_group_assignments_group_id"), table_name="user_group_assignments")
    op.drop_index(op.f("ix_user_group_assignments_board_id"), table_name="user_group_assignments")
    op.drop_table("user_group_assignments")
    op.drop_table("permission_group_permissions")
    op.drop_table("permission_groups")
    op.drop_table("permissions")
    # Alembic does not drop the enum type with the table.
    sa.Enum(name="group_scope").drop(op.get_bind(), checkfirst=False)

"""Add the user events to the activity_event enum.

Revision ID: b3d1f0a47c25
Revises: 238f84746e8d
Create Date: 2026-12-23 14:30:00.000000

Written by hand: Alembic does not notice a new value of an enum (a test does).

A migration is a frozen snapshot: it never imports from app/.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3d1f0a47c25"
down_revision: str | Sequence[str] | None = "238f84746e8d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_EVENTS = ("user.updated", "user.deactivated", "user.activated", "user.deleted")

OLD_EVENTS = (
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
)


def quoted(events: tuple[str, ...]) -> str:
    """The events as SQL text: 'user.updated', 'user.deleted'"""
    return ", ".join(f"'{event}'" for event in events)


def upgrade() -> None:
    for event in NEW_EVENTS:
        op.execute(f"ALTER TYPE activity_event ADD VALUE '{event}'")


def downgrade() -> None:
    # PostgreSQL cannot remove a value from an enum, so we make the old type again and move the
    # column to it. The rows with a new event do not fit in the old type: they are deleted.
    op.execute(f"DELETE FROM activity_log WHERE event::text IN ({quoted(NEW_EVENTS)})")
    op.execute("ALTER TYPE activity_event RENAME TO activity_event_old")
    op.execute(f"CREATE TYPE activity_event AS ENUM ({quoted(OLD_EVENTS)})")
    op.execute(
        "ALTER TABLE activity_log ALTER COLUMN event TYPE activity_event "
        "USING event::text::activity_event"
    )
    op.execute("DROP TYPE activity_event_old")

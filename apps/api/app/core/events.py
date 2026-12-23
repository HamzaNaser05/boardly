"""Every event the app can record, defined once (ADR 0008, docs/requirements.md).

Named `resource.action`, like the permission keys. There are two kinds:
- Board events are sent live to everyone viewing the board (FR-RT-04, FR-RT-05).
- Admin events (`group.*`, `user.*`) belong to no board and are never sent live. They are
  only saved in the activity log.
Board events are saved there too, except presence.

A new event needs a migration too: PostgreSQL has its own copy of this list.
"""

import enum


class ActivityEvent(enum.StrEnum):
    # --- Boards ---
    BOARD_UPDATED = "board.updated"
    BOARD_DELETED = "board.deleted"

    # --- Lists ---
    LIST_CREATED = "list.created"
    # Renamed.
    LIST_UPDATED = "list.updated"
    LIST_MOVED = "list.moved"
    LIST_DELETED = "list.deleted"

    # --- Cards ---
    CARD_CREATED = "card.created"
    # Title, description, due date or assignees.
    CARD_UPDATED = "card.updated"
    CARD_MOVED = "card.moved"
    CARD_DELETED = "card.deleted"

    # --- Comments (M6) ---
    COMMENT_CREATED = "comment.created"
    COMMENT_UPDATED = "comment.updated"
    COMMENT_DELETED = "comment.deleted"

    # --- Members of a board (M5) ---
    MEMBER_ADDED = "member.added"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    MEMBER_REMOVED = "member.removed"

    # --- Who is viewing the board (stretch) ---
    PRESENCE_JOINED = "presence.joined"
    PRESENCE_LEFT = "presence.left"

    # --- Admin events (M6): never sent live ---
    GROUP_CREATED = "group.created"
    GROUP_UPDATED = "group.updated"
    GROUP_DELETED = "group.deleted"
    # A system group is given to a user, or taken away.
    GROUP_ASSIGNED = "group.assigned"
    GROUP_UNASSIGNED = "group.unassigned"
    # An admin changes, blocks, lets back in or deletes somebody's account.
    USER_UPDATED = "user.updated"
    USER_DEACTIVATED = "user.deactivated"
    USER_ACTIVATED = "user.activated"
    USER_DELETED = "user.deleted"

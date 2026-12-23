"""Every permission key the app can check, defined once (ADR 0008, docs/permissions.md).

An endpoint says which key it needs, e.g. `require_permission(PermissionKey.CARD_DELETE)`.
The seed copies these keys, and their descriptions, into the `permissions` table.

Keys are named `resource.action`. A group is a set of keys: see app/core/builtin_groups.py.
"""

import enum
from collections.abc import Collection


class PermissionKey(enum.StrEnum):
    # --- Boards ---
    BOARD_CREATE = "board.create"
    BOARD_VIEW = "board.view"
    BOARD_UPDATE = "board.update"
    BOARD_DELETE = "board.delete"

    # --- Members of a board ---
    # Invite people as Editor or Viewer, change their role, remove them.
    MEMBER_MANAGE = "member.manage"
    # Add, demote or remove Admins.
    MEMBER_MANAGE_ADMINS = "member.manage_admins"

    # --- Lists ---
    LIST_CREATE = "list.create"
    # Rename and reorder.
    LIST_UPDATE = "list.update"
    LIST_DELETE = "list.delete"

    # --- Cards ---
    CARD_CREATE = "card.create"
    # Edit title and description, move, set the due date, assign members.
    CARD_UPDATE = "card.update"
    CARD_DELETE = "card.delete"

    # --- Comments ---
    COMMENT_CREATE = "comment.create"
    COMMENT_UPDATE_OWN = "comment.update_own"
    COMMENT_DELETE_OWN = "comment.delete_own"
    COMMENT_DELETE_ANY = "comment.delete_any"

    # --- Administration (system groups) ---
    USER_VIEW = "user.view"
    USER_UPDATE = "user.update"
    USER_DELETE = "user.delete"
    GROUP_VIEW = "group.view"
    GROUP_CREATE = "group.create"
    GROUP_UPDATE = "group.update"
    GROUP_DELETE = "group.delete"
    # Give a system group to a user, or take it away.
    GROUP_ASSIGN = "group.assign"
    ACTIVITY_READ = "activity.read"


# The text stored in permissions.description, and shown when a Super Admin builds a custom
# group (FR-ADM-03). A test checks that every key has one.
PERMISSION_DESCRIPTIONS: dict[PermissionKey, str] = {
    PermissionKey.BOARD_CREATE: "Create boards",
    PermissionKey.BOARD_VIEW: "View a board with its lists, cards and comments",
    PermissionKey.BOARD_UPDATE: "Edit a board's title and description",
    PermissionKey.BOARD_DELETE: "Delete a board",
    PermissionKey.MEMBER_MANAGE: "Invite members as Editor or Viewer, change roles, remove members",
    PermissionKey.MEMBER_MANAGE_ADMINS: "Add, demote or remove Admins",
    PermissionKey.LIST_CREATE: "Add lists to a board",
    PermissionKey.LIST_UPDATE: "Rename and reorder lists",
    PermissionKey.LIST_DELETE: "Delete lists and the cards in them",
    PermissionKey.CARD_CREATE: "Add cards to a list",
    PermissionKey.CARD_UPDATE: "Edit, move and assign cards, and set their due date",
    PermissionKey.CARD_DELETE: "Delete cards",
    PermissionKey.COMMENT_CREATE: "Comment on cards",
    PermissionKey.COMMENT_UPDATE_OWN: "Edit your own comments",
    PermissionKey.COMMENT_DELETE_OWN: "Delete your own comments",
    PermissionKey.COMMENT_DELETE_ANY: "Delete anyone's comment",
    PermissionKey.USER_VIEW: "View the list of users",
    PermissionKey.USER_UPDATE: "Edit any user",
    PermissionKey.USER_DELETE: "Delete or deactivate any user",
    PermissionKey.GROUP_VIEW: "View permission groups",
    PermissionKey.GROUP_CREATE: "Create custom system groups",
    PermissionKey.GROUP_UPDATE: "Rename custom system groups and change their permissions",
    PermissionKey.GROUP_DELETE: "Delete custom system groups",
    PermissionKey.GROUP_ASSIGN: "Give system groups to users and take them away",
    PermissionKey.ACTIVITY_READ: "Read the admin activity log",
}


def in_order(keys: Collection[str]) -> list[PermissionKey]:
    """The keys in the order of the enum. A key the code does not know any more (the seed never
    deletes one from the database) is left out."""
    return [key for key in PermissionKey if key.value in keys]

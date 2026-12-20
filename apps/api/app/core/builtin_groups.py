"""The seven built-in groups and what each one is allowed to do (docs/permissions.md).

This is the one place that says who can do what. The seed copies it into the database,
and the tests check it. If the table in docs/permissions.md changes, change it here too.
"""

from dataclasses import dataclass

from app.core.permissions import PermissionKey as P
from app.models.permission_group import GroupScope

# The keys the code looks groups up by (permission_groups.key).
SUPER_ADMIN_GROUP_KEY = "super_admin"
AUDITOR_GROUP_KEY = "auditor"
USER_GROUP_KEY = "user"
BOARD_OWNER_GROUP_KEY = "board_owner"
BOARD_ADMIN_GROUP_KEY = "board_admin"
BOARD_EDITOR_GROUP_KEY = "board_editor"
BOARD_VIEWER_GROUP_KEY = "board_viewer"


@dataclass(frozen=True)
class BuiltinGroup:
    key: str
    name: str
    scope: GroupScope
    permissions: frozenset[P]


# --- Board groups: the table "Board" in docs/permissions.md ---

_VIEWER = frozenset({P.BOARD_VIEW})

_EDITOR = _VIEWER | {
    P.LIST_CREATE,
    P.LIST_UPDATE,
    P.CARD_CREATE,
    P.CARD_UPDATE,
    P.COMMENT_CREATE,
    P.COMMENT_UPDATE_OWN,
    P.COMMENT_DELETE_OWN,
}

_ADMIN = _EDITOR | {
    P.BOARD_UPDATE,
    P.MEMBER_MANAGE,
    P.LIST_DELETE,
    P.CARD_DELETE,
    P.COMMENT_DELETE_ANY,
}

# The Owner can do everything an Admin can, plus delete the board and manage Admins.
_OWNER = _ADMIN | {P.BOARD_DELETE, P.MEMBER_MANAGE_ADMINS}

# --- System groups ---

# Auditor: read-only. Every "view" key, and the activity log. Because a system group counts
# on every board, board.view lets an Auditor open any board.
_AUDITOR = frozenset({P.BOARD_VIEW, P.USER_VIEW, P.GROUP_VIEW, P.ACTIVITY_READ})

# User: what every account may do on its own. Creating a board is the only action that is
# not on an existing board. (Changing your own name and settings needs a log-in, not a key.)
_USER = frozenset({P.BOARD_CREATE})

BUILTIN_GROUPS: tuple[BuiltinGroup, ...] = (
    # Super Admin: every permission.
    BuiltinGroup(SUPER_ADMIN_GROUP_KEY, "Super Admin", GroupScope.SYSTEM, frozenset(P)),
    BuiltinGroup(AUDITOR_GROUP_KEY, "Auditor", GroupScope.SYSTEM, _AUDITOR),
    BuiltinGroup(USER_GROUP_KEY, "User", GroupScope.SYSTEM, _USER),
    BuiltinGroup(BOARD_OWNER_GROUP_KEY, "Owner", GroupScope.BOARD, _OWNER),
    BuiltinGroup(BOARD_ADMIN_GROUP_KEY, "Admin", GroupScope.BOARD, _ADMIN),
    BuiltinGroup(BOARD_EDITOR_GROUP_KEY, "Editor", GroupScope.BOARD, _EDITOR),
    BuiltinGroup(BOARD_VIEWER_GROUP_KEY, "Viewer", GroupScope.BOARD, _VIEWER),
)

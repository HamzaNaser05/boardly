"""SQLAlchemy models. Alembic reads Base.metadata to find the tables.

Every model is imported here, so that importing `app.models` registers all tables.
"""

from app.models.activity_log import ActivityLog
from app.models.base import Base
from app.models.board import Board
from app.models.card import Card
from app.models.card_assignee import CardAssignee
from app.models.comment import Comment
from app.models.invitation import Invitation, InvitationStatus
from app.models.list import List
from app.models.permission import Permission
from app.models.permission_group import PermissionGroup, PermissionGroupPermission
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment

__all__ = [
    "ActivityLog",
    "Base",
    "Board",
    "Card",
    "CardAssignee",
    "Comment",
    "Invitation",
    "InvitationStatus",
    "List",
    "Permission",
    "PermissionGroup",
    "PermissionGroupPermission",
    "RefreshToken",
    "User",
    "UserGroupAssignment",
]

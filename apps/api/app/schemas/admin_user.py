"""Response bodies for the admin list of users (FR-ADM-07)."""

import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.user import UserRead


class UserGroupRead(BaseModel):
    """A system group that a user has."""

    # Lets us build it straight from a PermissionGroup model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_builtin: bool


class AdminUserRead(UserRead):
    """A user as an admin sees them, with their system groups. Their boards are not included."""

    is_active: bool
    groups: list[UserGroupRead]


class AdminUserPage(BaseModel):
    """Some of the users, newest accounts first."""

    users: list[AdminUserRead]
    # True if there are older ones. To get them, send the ID of the last user as `before`.
    has_more: bool

"""Request and response bodies for permission groups (FR-ADM-03)."""

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.permissions import PermissionKey
from app.models.permission_group import GROUP_NAME_MAX_LENGTH, GroupScope

# Spaces at the start and end are removed first, so "   " counts as empty.
GroupName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=GROUP_NAME_MAX_LENGTH),
]
# A set, so sending a key twice is the same as once. An unknown key is a 422. At least one:
# a group without permissions would do nothing.
GroupPermissions = Annotated[set[PermissionKey], Field(min_length=1)]


class PermissionRead(BaseModel):
    """One permission that a group can have."""

    key: PermissionKey
    description: str


class GroupCreate(BaseModel):
    """Body of POST /admin/groups."""

    # Unknown fields are rejected, so a client cannot send a key, a scope or is_builtin.
    model_config = ConfigDict(extra="forbid")

    name: GroupName
    permissions: GroupPermissions


class GroupUpdate(BaseModel):
    """Body of PATCH /admin/groups/{group_id}.

    Send only what should change. `permissions` is the whole new set, not what to add.
    """

    model_config = ConfigDict(extra="forbid")

    name: GroupName | None = None
    permissions: GroupPermissions | None = None

    @model_validator(mode="after")
    def check_something_is_sent(self) -> "GroupUpdate":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change.")
        # Leaving a field out means "keep it", so null would mean nothing.
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("A field cannot be null.")
        return self


class GroupRead(BaseModel):
    """A permission group as the API returns it."""

    id: uuid.UUID
    name: str
    scope: GroupScope
    # Built-in groups cannot be changed or deleted (FR-ADM-06).
    is_builtin: bool
    permissions: list[PermissionKey]

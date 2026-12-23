"""Request and response bodies for users."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.core.permissions import PermissionKey
from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from app.models.user import DISPLAY_NAME_MAX_LENGTH

# Spaces at the start and end are removed first, so "   " counts as empty.
DisplayName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=DISPLAY_NAME_MAX_LENGTH),
]


class UserCreate(BaseModel):
    """Sign-up form (FR-AUTH-01)."""

    # Unknown fields are rejected instead of silently ignored.
    model_config = ConfigDict(extra="forbid")

    # EmailStr checks the format with the email-validator library (no network calls).
    email: EmailStr
    display_name: DisplayName
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)


class UserRead(BaseModel):
    """A user as the API returns it. Never includes the password hash."""

    # Lets us build it straight from a User model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    is_verified: bool
    created_at: datetime


class CurrentUserRead(UserRead):
    """The logged-in user, with what they may do outside a board.

    The web app uses the permissions to show or hide the admin pages. That is only for
    convenience: every endpoint still checks the permission itself (NFR-SEC-05).
    """

    # From their system groups only. What they may do on a board is in the board's answer.
    permissions: list[PermissionKey]


class UserUpdate(BaseModel):
    """Body of PATCH /users/me (FR-AUTH-12) and PATCH /admin/users/{user_id} (FR-ADM-02).

    Only the display name can change. Unknown fields are rejected, so an admin cannot send an
    email or a password either: with one of those, they could take over the account.
    """

    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName

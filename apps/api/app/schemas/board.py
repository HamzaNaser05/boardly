"""Request and response bodies for boards (FR-BRD-01 to FR-BRD-03)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.core.permissions import PermissionKey
from app.models.board import BOARD_TITLE_MAX_LENGTH

# Checked here only. The database column is plain text, so changing it needs no migration.
BOARD_DESCRIPTION_MAX_LENGTH = 2000

# Spaces at the start and end are removed first, so "   " counts as empty.
BoardTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=BOARD_TITLE_MAX_LENGTH),
]
BoardDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=BOARD_DESCRIPTION_MAX_LENGTH)
]


class BoardRole(StrEnum):
    """The user's role on a board, as the dashboard shows it."""

    OWNER = "owner"
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


class BoardCreate(BaseModel):
    """Body of POST /boards (FR-BRD-01)."""

    # Unknown fields are rejected instead of silently ignored.
    model_config = ConfigDict(extra="forbid")

    title: BoardTitle
    description: BoardDescription | None = None


class BoardUpdate(BaseModel):
    """Body of PATCH /boards/{board_id} (FR-BRD-03).

    Send only what should change. A field that is left out stays as it is.
    """

    model_config = ConfigDict(extra="forbid")

    title: BoardTitle | None = None
    # null clears the description. Leaving it out keeps it.
    description: BoardDescription | None = None

    @model_validator(mode="after")
    def check_something_is_sent(self) -> "BoardUpdate":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change.")
        # A board always has a title, so "title": null is not allowed.
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("The title cannot be empty.")
        return self


class BoardRead(BaseModel):
    """A board as the API returns it."""

    # Lets us build it straight from a Board model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class BoardDetail(BoardRead):
    """One opened board, with what the logged-in user may do on it.

    The web app uses the permissions to hide the buttons the user cannot use. That is only
    for convenience: every endpoint still checks the permission itself (NFR-SEC-05).
    """

    permissions: list[PermissionKey]


class BoardListItem(BoardRead):
    """A board on the dashboard, with the logged-in user's role on it (FR-BRD-02)."""

    role: BoardRole

"""Request and response bodies for boards (FR-BRD-01, FR-BRD-02)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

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


class BoardListItem(BoardRead):
    """A board on the dashboard, with the logged-in user's role on it (FR-BRD-02)."""

    role: BoardRole

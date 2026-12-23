"""Request and response bodies for comments (FR-CMT-01 to FR-CMT-04)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# Checked here only. The database column is plain text, so changing it needs no migration.
# 5,000 characters is the limit of NFR-SEC-07.
COMMENT_BODY_MAX_LENGTH = 5_000

# Spaces and empty lines at the start and end are removed first, so "   " counts as empty.
CommentBody = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=COMMENT_BODY_MAX_LENGTH),
]


class CommentCreate(BaseModel):
    """Body of POST /boards/{board_id}/cards/{card_id}/comments (FR-CMT-01)."""

    # Unknown fields are rejected, so a client cannot choose the author.
    model_config = ConfigDict(extra="forbid")

    body: CommentBody


class CommentUpdate(BaseModel):
    """Body of PATCH /boards/{board_id}/cards/{card_id}/comments/{comment_id} (FR-CMT-03)."""

    model_config = ConfigDict(extra="forbid")

    body: CommentBody


class CommentAuthorRead(BaseModel):
    """Who wrote a comment. Only what the card shows: never the email."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str


class CommentRead(BaseModel):
    """A comment as the API returns it."""

    # Lets us build it straight from a Comment model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    card_id: uuid.UUID
    # null if the author's account was deleted.
    author: CommentAuthorRead | None
    body: str
    created_at: datetime
    # null if it was never edited (FR-CMT-02).
    edited_at: datetime | None


class CommentPage(BaseModel):
    """Some of the comments of a card, newest first (FR-CMT-02, FR-CMT-04)."""

    comments: list[CommentRead]
    # True if there are older ones. To get them, send the ID of the last comment as `before`.
    has_more: bool

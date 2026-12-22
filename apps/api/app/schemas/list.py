"""Request and response bodies for lists (FR-LST-01, FR-LST-02, FR-LST-04)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.list import LIST_TITLE_MAX_LENGTH

# Spaces at the start and end are removed first, so "   " counts as empty.
ListTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=LIST_TITLE_MAX_LENGTH),
]


class ListCreate(BaseModel):
    """Body of POST /boards/{board_id}/lists (FR-LST-01)."""

    # Unknown fields are rejected, so a client cannot send a position or a board_id.
    model_config = ConfigDict(extra="forbid")

    title: ListTitle


class ListUpdate(BaseModel):
    """Body of PATCH /boards/{board_id}/lists/{list_id}: rename a list (FR-LST-02)."""

    # Unknown fields are rejected, so a client cannot send a position or a board_id.
    model_config = ConfigDict(extra="forbid")

    title: ListTitle


class ListMove(BaseModel):
    """Body of POST /boards/{board_id}/lists/{list_id}/move (FR-LST-04)."""

    # Unknown fields are rejected, so a client cannot send a position.
    model_config = ConfigDict(extra="forbid")

    # The list it goes right after; null means the first place. It has no default, so a client
    # that forgets it gets an error instead of moving the list to the start.
    after_list_id: uuid.UUID | None


class ListRead(BaseModel):
    """A list as the API returns it.

    The position is not sent: the lists already come in order, and a live event says which
    list the moved one goes after.
    """

    # Lets us build it straight from a List model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    board_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

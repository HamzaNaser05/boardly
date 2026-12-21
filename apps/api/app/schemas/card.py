"""Request and response bodies for cards (FR-CRD-01)."""

import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.card import CARD_TITLE_MAX_LENGTH

# Spaces at the start and end are removed first, so "   " counts as empty.
CardTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CARD_TITLE_MAX_LENGTH),
]


class CardCreate(BaseModel):
    """Body of POST /boards/{board_id}/lists/{list_id}/cards (FR-CRD-01)."""

    # Unknown fields are rejected, so a client cannot send a position, a board_id or a version.
    model_config = ConfigDict(extra="forbid")

    title: CardTitle


class CardRead(BaseModel):
    """A card as the API returns it.

    The position is not sent: the cards already come in order. The assignees will be added
    with the assignees endpoints (FR-CRD-06).
    """

    # Lets us build it straight from a Card model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    list_id: uuid.UUID
    board_id: uuid.UUID
    title: str
    description: str | None
    due_date: date | None
    # Goes up by 1 on every update. A later edit must send the version it saw (FR-CRD-08).
    version: int
    created_at: datetime
    updated_at: datetime

"""Request and response bodies for cards (FR-CRD-01, FR-CRD-02, FR-CRD-04 to FR-CRD-06,
FR-CRD-08, FR-RT-01).
"""

import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.card import CARD_TITLE_MAX_LENGTH

# Checked here only. The database column is plain text, so changing it needs no migration.
# 10,000 characters is the limit of NFR-SEC-07.
CARD_DESCRIPTION_MAX_LENGTH = 10_000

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


CardDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=CARD_DESCRIPTION_MAX_LENGTH)
]


class CardUpdate(BaseModel):
    """Body of PATCH /boards/{board_id}/cards/{card_id} (FR-CRD-04, FR-CRD-05, FR-CRD-08).

    Send the version you saw, and only what should change. A field that is left out stays as
    it is. The list, the board and the position cannot be changed here.
    """

    model_config = ConfigDict(extra="forbid")

    # The version of the card the user was looking at. If the card has changed since, the
    # answer is 409 (FR-CRD-08).
    version: Annotated[int, Field(ge=1)]
    title: CardTitle | None = None
    # null (or only spaces) removes the description.
    description: CardDescription | None = None
    # null clears the due date. A date has no time: "2027-01-15".
    due_date: date | None = None

    @model_validator(mode="after")
    def check_something_is_sent(self) -> "CardUpdate":
        if not self.model_fields_set - {"version"}:
            raise ValueError("Send at least one field to change.")
        # A card always has a title, so "title": null is not allowed.
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("The title cannot be empty.")
        return self


class CardMove(BaseModel):
    """Body of POST /boards/{board_id}/cards/{card_id}/move (FR-RT-01)."""

    # Unknown fields are rejected, so a client cannot send a position.
    model_config = ConfigDict(extra="forbid")

    # The version of the card the user was looking at, as in CardUpdate.
    version: Annotated[int, Field(ge=1)]
    # The list the card goes to. It can be the list it is already in.
    list_id: uuid.UUID
    # The card it goes right after; null means the first place in the list. It has no default,
    # so a client that forgets it gets an error instead of moving the card to the top.
    after_card_id: uuid.UUID | None


class CardAssigneeRead(BaseModel):
    """A user assigned to a card. Only what the card shows: never the email."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str


class CardRead(BaseModel):
    """A card as the API returns it.

    The position is not sent: the cards already come in order.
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
    # Sorted by name. Empty when nobody is assigned (FR-CRD-06).
    assignees: list[CardAssigneeRead]
    created_at: datetime
    updated_at: datetime

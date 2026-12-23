"""Response bodies for the admin list of boards (FR-ADM-10)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BoardOwnerRead(BaseModel):
    """The Owner of a board. No email: a person who may see boards may not always see users."""

    # Lets us build it straight from a User model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str


class AdminBoardRead(BaseModel):
    """A board as an admin sees it in the list."""

    id: uuid.UUID
    title: str
    created_at: datetime
    owner: BoardOwnerRead
    # The Owner counts too.
    member_count: int
    card_count: int


class AdminBoardPage(BaseModel):
    """Some of the boards, newest first."""

    boards: list[AdminBoardRead]
    # True if there are older ones. To get them, send the ID of the last board as `before`.
    has_more: bool

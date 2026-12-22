"""Request and response bodies for board members (FR-CRD-06, FR-COL-08)."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.board import BoardRole

# The roles a member can be given. Owner is left out: ownership only passes automatically
# (FR-BRD-06).
AssignableRole = Literal[BoardRole.ADMIN, BoardRole.EDITOR, BoardRole.VIEWER]


class MemberRead(BaseModel):
    """A member of a board. Only what the board shows: never the email."""

    id: uuid.UUID
    display_name: str
    role: BoardRole


class MemberUpdate(BaseModel):
    """Body of PATCH /boards/{board_id}/members/{user_id} (FR-COL-08)."""

    model_config = ConfigDict(extra="forbid")

    role: AssignableRole

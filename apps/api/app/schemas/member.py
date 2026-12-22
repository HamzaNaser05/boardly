"""Response bodies for board members (FR-CRD-06)."""

import uuid

from pydantic import BaseModel

from app.schemas.board import BoardRole


class MemberRead(BaseModel):
    """A member of a board. Only what the board shows: never the email."""

    id: uuid.UUID
    display_name: str
    role: BoardRole

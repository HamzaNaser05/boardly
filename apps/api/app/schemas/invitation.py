"""Request and response bodies for board invitations (FR-COL-01 to FR-COL-07)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.schemas.board import BoardRole

# The roles an invitation can offer. Owner is left out: nobody can be invited as Owner.
InvitationRole = Literal[BoardRole.ADMIN, BoardRole.EDITOR, BoardRole.VIEWER]


class InvitationCreate(BaseModel):
    """Body of POST /boards/{board_id}/invitations (FR-COL-01)."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: InvitationRole


class InvitationRead(BaseModel):
    """A pending invitation. Never the token: only the email holds the link."""

    id: uuid.UUID
    email: str
    role: BoardRole
    # None if that user was deleted later.
    invited_by_name: str | None
    sent_at: datetime
    expires_at: datetime
    # True once expires_at has passed: the link does not work any more.
    is_expired: bool

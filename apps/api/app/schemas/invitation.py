"""Request and response bodies for board invitations (FR-COL-01 to FR-COL-07)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.auth import LINK_TOKEN_MAX_LENGTH
from app.schemas.board import BoardRole
from app.schemas.member import AssignableRole


class InvitationCreate(BaseModel):
    """Body of POST /boards/{board_id}/invitations (FR-COL-01)."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # Nobody can be invited as Owner.
    role: AssignableRole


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


class InvitationAccept(BaseModel):
    """Body of POST /invitations/accept: the token from the link in the email (FR-COL-05)."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=LINK_TOKEN_MAX_LENGTH)


class InvitationAccepted(BaseModel):
    """The board the user just joined, so the web app can open it."""

    board_id: uuid.UUID
    role: BoardRole

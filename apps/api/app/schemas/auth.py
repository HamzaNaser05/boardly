"""Request and response bodies for log-in."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.security import PASSWORD_MAX_LENGTH


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # No minimum here: if the minimum ever grows, older passwords must still log in.
    # The maximum stays, so nobody can make us hash a huge text.
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class TokenRead(BaseModel):
    """The answer to a successful log-in."""

    access_token: str
    # "bearer": send it as the header `Authorization: Bearer <access_token>`.
    token_type: Literal["bearer"] = "bearer"
    # Seconds until the token expires, so the frontend knows when to renew it.
    expires_in: int

"""Request and response bodies for log-in and email verification."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.security import PASSWORD_MAX_LENGTH

# Our tokens are about 43 characters. The limit only stops absurdly long input.
VERIFICATION_TOKEN_MAX_LENGTH = 200


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # No minimum here: if the minimum ever grows, older passwords must still log in.
    # The maximum stays, so nobody can make us hash a huge text.
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class VerifyEmailRequest(BaseModel):
    """The token from the link in the verification email."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=VERIFICATION_TOKEN_MAX_LENGTH)


class TokenRead(BaseModel):
    """The answer to a successful log-in."""

    access_token: str
    # "bearer": send it as the header `Authorization: Bearer <access_token>`.
    token_type: Literal["bearer"] = "bearer"
    # Seconds until the token expires, so the frontend knows when to renew it.
    expires_in: int

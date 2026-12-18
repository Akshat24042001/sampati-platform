from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256, repr=False)


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    role: str
    permissions: list[str]


class EmptyOut(BaseModel):
    """Reply data for actions that return nothing."""


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut

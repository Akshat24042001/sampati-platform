from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Support is for Sampati staff and is time limited (blueprint 9.1), so it is not offered here.
AssignableRole = Literal["Owner", "Admin", "Supervisor", "Viewer"]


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


class UserRow(BaseModel):
    id: uuid.UUID
    username: str
    role: str
    is_active: bool
    last_login_at: datetime | None


class UserAdd(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    role: AssignableRole
    password: str = Field(min_length=1, max_length=256, repr=False)


class UserChange(BaseModel):
    role: AssignableRole | None = None
    is_active: bool | None = None


class PasswordReset(BaseModel):
    password: str = Field(min_length=1, max_length=256, repr=False)

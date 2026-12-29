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
    features: dict[str, str]
    technical: bool
    hidden_tabs: list[str] = Field(default_factory=list)  # pages this site was not given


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
    # What the admin chose for this person (D69). Null means everything the role and the site allow.
    features: dict[str, str] | None
    camera_ids: list[uuid.UUID] | None


class UserAdd(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    role: AssignableRole
    features: dict[str, str] | None = None
    camera_ids: list[uuid.UUID] | None = Field(default=None, max_length=1000)
    password: str = Field(min_length=1, max_length=256, repr=False)


class UserChange(BaseModel):
    role: AssignableRole | None = None
    is_active: bool | None = None
    # Leave out to keep. Null takes the limit away.
    features: dict[str, str] | None = None
    camera_ids: list[uuid.UUID] | None = Field(default=None, max_length=1000)


class FeatureChoice(BaseModel):
    name: str
    levels: list[str]  # lowest first; the last one is what the role gives


class CameraChoice(BaseModel):
    id: uuid.UUID
    name: str


class AccessChoicesOut(BaseModel):
    """What can be chosen per person, by role. A role that is not listed cannot be limited."""

    features: dict[str, list[FeatureChoice]]
    camera_roles: list[str]
    cameras: list[CameraChoice]


class PasswordReset(BaseModel):
    password: str = Field(min_length=1, max_length=256, repr=False)

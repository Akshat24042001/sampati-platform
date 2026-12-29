"""Shapes for Aivaura's own page. No reply ever holds a saved key, only whether it is set and its ending."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field


class ProviderLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256, repr=False)
    code: str = Field(min_length=6, max_length=40, repr=False)  # the phone code, or the recovery code


class LimitsIO(BaseModel):
    cameras: int | None = Field(default=None, ge=1, le=1000)
    users: int | None = Field(default=None, ge=1, le=1000)
    end_date: date | None = None


class FeatureOut(BaseModel):
    name: str
    levels: list[str]  # what it can be set to
    level: str


class SecretOut(BaseModel):
    name: str
    is_set: bool
    hint: str
    updated_at: datetime | None


CameraLimit = Annotated[int, Field(ge=1, le=1000)]


class ProviderStateOut(BaseModel):
    plan: str
    number: int
    features: list[FeatureOut]
    plans: dict[str, dict[str, str]]
    limits: LimitsIO
    cameras_used: int
    users_used: int
    secrets: list[SecretOut]
    # Use case id -> on how many cameras (None: no limit). None: any rule can be made, as before (D73).
    use_cases: dict[uuid.UUID, int | None] | None
    tabs: list[str]
    hidden_tabs: list[str]


class FeaturesIn(BaseModel):
    plan: str = Field(max_length=20)
    levels: dict[str, str]
    limits: LimitsIO
    use_cases: dict[uuid.UUID, CameraLimit | None] | None = None  # None keeps what the site has
    hidden_tabs: list[str] | None = None
    password: str = Field(min_length=1, max_length=256, repr=False)


class AiUseOut(BaseModel):
    questions: int
    unanswered: int
    rupees: float


class SecretIn(BaseModel):
    value: str = Field(max_length=2000, repr=False)  # empty takes it away


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=256, repr=False)


class PasswordChangeIn(PasswordIn):
    new_password: str = Field(min_length=1, max_length=256, repr=False)


class CodesOut(BaseModel):
    """Shown once, when the codes are made."""

    secret: str
    link: str
    recovery_code: str


class CreatedOut(BaseModel):
    id: uuid.UUID

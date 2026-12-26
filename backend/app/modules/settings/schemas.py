from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field

from backend.app.core.setting_def import Kind, Level, Permission, SettingType


class SettingOut(BaseModel):
    key: str
    label: str
    help: str
    type: SettingType
    value: Any
    source: str
    default: Any
    minimum: float | None
    maximum: float | None
    choices: list[str]
    levels: list[Level]
    permission: Permission
    kind: Kind
    risky: bool


class EmptyOut(BaseModel):
    """Reply data for actions that return nothing."""


class SettingSet(BaseModel):
    level: Level
    target_id: uuid.UUID | None = None
    value: Any
    reason: str | None = Field(default=None, max_length=500)


class LanguageOut(BaseModel):
    language: str

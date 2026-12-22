"""Safety kit replies and requests. Every item is a Preview (D34)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

BodyArea = Literal["head", "torso", "feet", "hands", "any"]
TestStatus = Literal["pending", "done", "failed"]
MAX_ITEMS_PER_TEST = 20


def _words(value: str) -> str:
    text = " ".join(value.split())
    if not any(c.isalpha() for c in text):
        raise ValueError("Type at least one word, for example: helmet. hard hat.")
    return text if text.endswith(".") else f"{text}."


class PpeItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    words: str
    body_area: BodyArea
    enabled: bool
    preview: bool = True


class PpeItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    words: str = Field(min_length=1, max_length=500)
    body_area: BodyArea
    enabled: bool = True

    @field_validator("words")
    @classmethod
    def _clean(cls, value: str) -> str:
        return _words(value)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Give the item a name.")
        return text


class PpeItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    words: str | None = Field(default=None, min_length=1, max_length=500)
    body_area: BodyArea | None = None
    enabled: bool | None = None

    @field_validator("words")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return None if value is None else _words(value)


class PpeTestIn(BaseModel):
    camera_id: uuid.UUID
    item_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_ITEMS_PER_TEST)


class PersonResult(BaseModel):
    number: int
    items: dict[str, bool]


class PpeTestOut(BaseModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    item_ids: list[uuid.UUID]
    status: TestStatus
    message: str | None
    people: list[PersonResult] | None
    has_picture: bool
    created_at: datetime
    finished_at: datetime | None

"""Version request and reply shapes (blueprint 4.4): list, draft, See changes, publish, undo."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, JsonValue

from backend.app.modules.rules.models import ConfigVersion

MAX_NOTE = 300
Kind = Literal["zone", "rule"]
Change = Literal["added", "removed", "changed"]


class VersionOut(BaseModel):
    number: int
    status: str
    note: str | None
    created_by: str
    created_at: datetime
    published_by: str | None
    published_at: datetime | None
    in_use: bool

    @classmethod
    def of(cls, v: ConfigVersion, in_use: bool) -> VersionOut:
        return cls(
            number=v.number,
            status=v.status,
            note=v.note,
            created_by=v.created_by,
            created_at=v.created_at,
            published_by=v.published_by,
            published_at=v.published_at,
            in_use=in_use,
        )


class FieldChange(BaseModel):
    field: str
    old: JsonValue = None
    new: JsonValue = None


class ItemChange(BaseModel):
    kind: Kind
    key: str
    name: str
    change: Change
    fields: list[FieldChange]


class ChangesOut(BaseModel):
    """Draft against the version in use. `base` is None when nothing was published yet."""

    base: int | None
    draft: int | None
    changes: list[ItemChange]


class PublishIn(BaseModel):
    note: str | None = Field(default=None, max_length=MAX_NOTE)


class VisionVersionOut(BaseModel):
    """`published` is the version that should be running; `loaded` is what vision says it runs.
    The screens warn when vision is still behind after `wait_seconds`."""

    published: int | None
    loaded: int | None
    wait_seconds: int

"""Camera reply. It says whether a password is stored, never the password or an address with a login."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CameraOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_kind: str
    enabled: bool
    host: str | None = None
    port: int | None = None
    main_path: str | None = None
    sub_path: str | None = None
    username: str | None = None
    has_password: bool = False
    privacy_confirmed_at: datetime | None = None

    @classmethod
    def of(cls, camera: object) -> CameraOut:
        out = cls.model_validate(camera)
        out.has_password = getattr(camera, "password_enc", None) is not None
        return out

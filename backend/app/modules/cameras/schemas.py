"""Camera reply. It says whether a password is stored, never the password or an address with a login."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr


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


MAX_PORT = 65535


class CameraCreate(BaseModel):
    """Wizard save. `privacy_confirmed` must be true or the API refuses."""

    name: str = Field(min_length=1, max_length=200)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=554, ge=1, le=MAX_PORT)
    main_path: str = Field(default="", max_length=500)
    sub_path: str = Field(default="", max_length=500)
    username: str = Field(max_length=200)
    password: SecretStr
    enabled: bool = True
    privacy_confirmed: bool = False


class CameraUpdate(BaseModel):
    """Edit. Leave `password` out to keep the old one."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    host: str | None = Field(default=None, min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=MAX_PORT)
    main_path: str | None = Field(default=None, max_length=500)
    sub_path: str | None = Field(default=None, max_length=500)
    username: str | None = Field(default=None, max_length=200)
    password: SecretStr | None = None


class CameraEnable(BaseModel):
    privacy_confirmed: bool = False


class CameraTestIn(BaseModel):
    """Address fields plus login, or `camera_id` to fill the gaps (and the password) from a saved camera."""

    camera_id: uuid.UUID | None = None
    host: str | None = Field(default=None, min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=MAX_PORT)
    sub_path: str | None = Field(default=None, max_length=500)
    username: str | None = Field(default=None, max_length=200)
    password: SecretStr | None = None


class CameraTestOut(BaseModel):
    """Result of one test. `image_base64` is a JPEG for the screen only and is never stored."""

    ok: bool
    reason: str | None = None
    message: str | None = None
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    image_base64: str | None = None

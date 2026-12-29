"""Camera reply. It says whether a password is stored, never the password or an address with a login."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, model_validator

from backend.app.modules.cameras.address import clean_host, clean_path, unpack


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
    def of(cls, camera: object, *, technical: bool = True) -> CameraOut:
        """Without `technical` the address and login name are left out, not only hidden on the screen."""
        out = cls.model_validate(camera)
        if not technical:
            return cls(
                id=out.id,
                name=out.name,
                source_kind=out.source_kind,
                enabled=out.enabled,
                privacy_confirmed_at=out.privacy_confirmed_at,
            )
        out.has_password = getattr(camera, "password_enc", None) is not None
        return out


MAX_PORT = 65535
Host = Annotated[str, Field(min_length=1, max_length=255), AfterValidator(clean_host)]
StreamPath = Annotated[str, Field(max_length=500), AfterValidator(clean_path)]


class _Address(BaseModel):
    """A whole address pasted in the address box fills the other fields."""

    @model_validator(mode="before")
    @classmethod
    def _unpack(cls, data: Any) -> Any:
        return unpack(data)


class CameraCreate(_Address):
    """Wizard save. `privacy_confirmed` must be true or the API refuses."""

    name: str = Field(min_length=1, max_length=200)
    host: Host
    port: int = Field(default=554, ge=1, le=MAX_PORT)
    main_path: StreamPath = ""
    sub_path: StreamPath = ""
    username: str = Field(max_length=200)
    password: SecretStr
    enabled: bool = True
    privacy_confirmed: bool = False


class CameraUpdate(_Address):
    """Edit. Leave `password` out to keep the old one."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    host: Host | None = None
    port: int | None = Field(default=None, ge=1, le=MAX_PORT)
    main_path: StreamPath | None = None
    sub_path: StreamPath | None = None
    username: str | None = Field(default=None, max_length=200)
    password: SecretStr | None = None


class CameraEnable(BaseModel):
    privacy_confirmed: bool = False


class CameraTestIn(_Address):
    """Address fields plus login, or `camera_id` to fill the gaps (and the password) from a saved camera."""

    camera_id: uuid.UUID | None = None
    host: Host | None = None
    port: int | None = Field(default=None, ge=1, le=MAX_PORT)
    sub_path: StreamPath | None = None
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
    sub_path: str | None = None
    main_path: str | None = None
    image_base64: str | None = None


class FoundCamera(BaseModel):
    """A device that answered on this PC's network. `added` when a saved camera has that address."""

    host: str
    name: str | None = None
    added: bool = False

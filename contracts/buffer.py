"""Shared types of the local buffer (blueprint 3.5 rule 2, D32)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict


class BufferSettings(BaseModel):
    """What the buffer reads from the settings registry (docs/SETTINGS.md section 10 and 1)."""

    model_config = ConfigDict(frozen=True)

    keep_hours: int = 24
    min_free_disk_gb: int = 20
    connect_timeout_seconds: float = 10.0
    read_timeout_seconds: float = 10.0
    reconnect_first_wait_seconds: float = 2.0
    reconnect_max_wait_seconds: float = 60.0


class BufferCamera(BaseModel):
    """One camera the buffer should copy: an enabled rtsp camera with the buffer switched on."""

    model_config = ConfigDict(frozen=True)

    camera_id: uuid.UUID

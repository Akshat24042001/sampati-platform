"""Read which cameras to copy, and the buffer settings, from the database (read-only, no passwords)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import MetaData, Table, select
from sqlalchemy.ext.asyncio import AsyncEngine

from contracts.buffer import BufferCamera, BufferSettings

TABLES = ("cameras", "setting_values")
KEY_ENABLED = "buffer.enabled"
KEYS = {
    "buffer.keep_hours": "keep_hours",
    "buffer.min_free_disk_gb": "min_free_disk_gb",
    "camera.connect_timeout_seconds": "connect_timeout_seconds",
    "camera.read_timeout_seconds": "read_timeout_seconds",
    "camera.reconnect_first_wait_seconds": "reconnect_first_wait_seconds",
    "camera.reconnect_max_wait_seconds": "reconnect_max_wait_seconds",
}


def pick(rows: list[Any], key: str, camera_id: uuid.UUID | None) -> Any | None:
    """Camera value first, then site value, else None (the caller keeps its default)."""
    mine = [r for r in rows if r.key == key]
    for level, target in (("camera", camera_id), ("site", None)):
        if level == "camera" and target is None:
            continue
        for r in mine:
            if r.level == level and r.target_id == target:
                return r.value
    return None


def build(camera_rows: list[Any], setting_rows: list[Any]) -> tuple[BufferSettings, list[BufferCamera]]:
    """Pure: rows in, settings and cameras out. Only enabled rtsp cameras with the buffer on."""
    found = {field: pick(setting_rows, key, None) for key, field in KEYS.items()}
    settings = BufferSettings(**{k: v for k, v in found.items() if v is not None})
    cameras = [
        BufferCamera(camera_id=c.id)
        for c in camera_rows
        if c.enabled and c.source_kind == "rtsp" and pick(setting_rows, KEY_ENABLED, c.id) is not False
    ]
    return settings, cameras


class BufferReader:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._tables: dict[str, Table] = {}

    @property
    def ready(self) -> bool:
        return bool(self._tables)

    async def connect(self) -> None:
        metadata = MetaData()
        async with self._engine.connect() as conn:
            await conn.run_sync(lambda c: metadata.reflect(c, only=list(TABLES)))
        self._tables = dict(metadata.tables)

    async def load(self) -> tuple[BufferSettings, list[BufferCamera]]:
        cams, sv = self._tables["cameras"], self._tables["setting_values"]
        keys = [KEY_ENABLED, *KEYS]
        async with self._engine.connect() as conn:
            cam_rows = (await conn.execute(select(cams.c.id, cams.c.enabled, cams.c.source_kind))).all()
            setting_rows = (
                await conn.execute(
                    select(sv.c.key, sv.c.level, sv.c.target_id, sv.c.value).where(sv.c.key.in_(keys))
                )
            ).all()
        return build(list(cam_rows), list(setting_rows))

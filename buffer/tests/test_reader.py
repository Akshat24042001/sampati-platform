"""Which cameras the buffer copies, and its settings, from fake rows."""

from __future__ import annotations

import uuid
from types import SimpleNamespace as Row

from buffer.reader import build


def cam(enabled: bool = True, kind: str = "rtsp") -> Row:
    return Row(id=uuid.uuid4(), enabled=enabled, source_kind=kind)


def test_only_enabled_rtsp_cameras_with_buffer_on() -> None:
    good, off, disabled, clip = cam(), cam(), cam(enabled=False), cam(kind="file")
    rows = [Row(key="buffer.enabled", level="camera", target_id=off.id, value=False)]
    _, cameras = build([good, off, disabled, clip], rows)
    assert [c.camera_id for c in cameras] == [good.id]


def test_settings_defaults_and_site_values() -> None:
    settings, _ = build([], [Row(key="buffer.keep_hours", level="site", target_id=None, value=48)])
    assert settings.keep_hours == 48
    assert settings.min_free_disk_gb == 20

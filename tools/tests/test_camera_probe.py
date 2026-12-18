import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from tools import recorder_part
from tools.camera_store import CameraInfo, build_rtsp_url, find_camera
from tools.probe_stats import (
    PacketSample,
    clock_offset_s,
    format_report,
    parse_isapi_time,
    summarize,
)
from tools.record_clip import clip_path, remux
from tools.recorder_probe import measure_stream
from vision.sources.base import redact_url

PASSWORD = "P@ss:w/rd#9"
CAM = CameraInfo(
    "2", "Office floor", "192.168.1.202", 554, "/Streaming/Channels/101", "/Streaming/Channels/102"
)


def test_url_building_quotes_login() -> None:
    url = build_rtsp_url(CAM, "sub", "admin", PASSWORD)
    assert url == "rtsp://admin:P%40ss%3Aw%2Frd%239@192.168.1.202:554/Streaming/Channels/102"
    assert build_rtsp_url(CAM, "main", "admin", "x").endswith("/Streaming/Channels/101")


def test_redaction_hides_password() -> None:
    safe = redact_url(build_rtsp_url(CAM, "sub", "admin", PASSWORD))
    assert safe == "rtsp://admin:***@192.168.1.202:554/Streaming/Channels/102"


def test_find_camera_and_clip_name(tmp_path: Path) -> None:
    assert find_camera([CAM], "office FLOOR") is CAM
    with pytest.raises(KeyError):
        find_camera([CAM], "nope")
    now = datetime(2026, 12, 18, 8, 0, 0, tzinfo=UTC)
    assert clip_path(CAM, "sub", now, tmp_path).name == "Office_floor_sub_20261218T080000Z.mp4"


def test_summarize_measures() -> None:
    samples = [PacketSample(i * 0.1, 1000, i % 20 == 0) for i in range(41)]
    s = summarize("h264", 640, 360, samples)
    assert s.fps == pytest.approx(10.0)
    assert s.key_spacing_s == pytest.approx(2.0)
    assert s.bitrate_kbps == pytest.approx(41 * 1000 * 8 / 4.0 / 1000)
    assert summarize("h264", 1, 1, []).fps == 0.0


def test_parse_time_with_offset_and_posix_zone() -> None:
    a = parse_isapi_time("<localTime>2026-12-18T13:00:00+05:30</localTime>")
    assert a == datetime(2026, 12, 18, 7, 30, tzinfo=UTC)
    b = parse_isapi_time("<localTime>2026-12-18T13:00:00</localTime><timeZone>CST+5:30:00</timeZone>")
    assert b == a
    with pytest.raises(ValueError):
        parse_isapi_time("<x/>")


def test_clock_offset_sign() -> None:
    t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC)
    dev = datetime(2026, 1, 1, 0, 0, 4, tzinfo=UTC)
    assert clock_offset_s(dev, t0, t1) == pytest.approx(3.0)


def test_report_has_tables_and_skip_note() -> None:
    stats = summarize("h264", 640, 360, [PacketSample(i * 0.1, 500, i % 10 == 0) for i in range(30)])
    text = format_report(
        "2026-12-18", [("Office floor", "sub", stats), ("Pantry", "main", None)], [("Pantry", "h", 1.5)], []
    )
    assert "| Office floor | sub | h264 | 640x360 |" in text
    assert "| Pantry | main | failed |" in text
    assert "+1.5" in text
    assert "recorder login not provided, skipped" in text


def test_no_log_line_has_password(
    caplog: pytest.LogCaptureFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "rtsp://admin:" + "Zq7secretpw" + "@127.0.0.1:9/x"
    with caplog.at_level(logging.DEBUG):
        assert measure_stream(url, 1) is None
        remux(url, tmp_path / "o.mp4", 1)

        def boom(*args: object, **kwargs: object) -> None:
            raise httpx.ConnectError("Zq7secretpw")

        monkeypatch.setattr(httpx, "get", boom)
        lines = recorder_part.probe_recorder("127.0.0.1", "admin", "Zq7secretpw")
    assert caplog.records
    assert all("Zq7secretpw" not in r.getMessage() for r in caplog.records)
    assert all("Zq7secretpw" not in line for line in lines)

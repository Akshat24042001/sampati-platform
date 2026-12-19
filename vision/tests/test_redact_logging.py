"""vision's logging setup masks camera logins in any log line."""

from __future__ import annotations

import io
import logging

import pytest

from vision.service import configure_logging

PASSWORD = "secret123"


def test_vision_logging_hides_stream_passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    root = logging.getLogger()
    saved = root.handlers[:]
    stream = io.StringIO()
    monkeypatch.setattr("sys.stdout", stream)
    try:
        root.handlers = []
        configure_logging()
        logging.getLogger("vision.test").info("open rtsp://u:%s@10.0.0.1/x", PASSWORD)
        logging.getLogger("vision.test").info(f"open rtsp://u:{PASSWORD}@10.0.0.1/x")
        for handler in root.handlers:
            handler.flush()
    finally:
        root.handlers = saved
    assert "rtsp://***@10.0.0.1/x" in stream.getvalue()
    assert PASSWORD not in stream.getvalue()

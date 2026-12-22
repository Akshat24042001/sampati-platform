"""Every JSON route must describe its reply in the OpenAPI file."""

from __future__ import annotations

from typing import Any

from backend.app.main import app

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
STREAM_TYPE = "text/event-stream"
IMAGE_TYPE = "image/jpeg"  # the frozen camera picture: bytes, not a JSON reply
MJPEG_TYPE = "multipart/x-mixed-replace; boundary=frame"  # detection view stream
ZIP_TYPE = "application/zip"  # training pictures export (D48): a file, not a JSON reply
JSON_TYPE = "application/json"


def _success(op: dict[str, Any]) -> dict[str, Any]:
    codes = [c for c in op["responses"] if c.startswith("2")]
    assert codes, "no 2xx response"
    reply: dict[str, Any] = op["responses"][codes[0]]
    return reply


def test_every_route_documents_its_reply() -> None:
    paths = app.openapi()["paths"]
    checked = 0
    for path, item in paths.items():
        for method, op in item.items():
            if method not in HTTP_METHODS:
                continue
            content = _success(op).get("content", {})
            if any(t in content for t in (STREAM_TYPE, IMAGE_TYPE, MJPEG_TYPE, ZIP_TYPE)):
                continue
            schema = content.get(JSON_TYPE, {}).get("schema", {})
            assert schema and schema != {}, f"{method.upper()} {path} has no reply schema"
            checked += 1
    assert checked >= 10


def test_live_is_documented_as_event_stream() -> None:
    op = app.openapi()["paths"]["/api/v1/live"]["get"]
    assert STREAM_TYPE in _success(op)["content"]

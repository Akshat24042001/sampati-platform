"""Measure cameras (and the recorder when its login is in the environment). Read only.

Usage: python -m tools.recorder_probe [--seconds 20]
Recorder part needs SAMPATI_RECORDER_HOST, SAMPATI_RECORDER_USER, SAMPATI_RECORDER_PASSWORD.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import av
import httpx

from tools.camera_store import ROOT, CameraInfo, build_rtsp_url, load_cameras, load_login
from tools.probe_stats import (
    PacketSample,
    StreamStats,
    clock_offset_s,
    format_report,
    parse_isapi_time,
    summarize,
)
from tools.recorder_part import probe_recorder
from vision.sources.base import redact_url

logger = logging.getLogger("recorder_probe")
OPEN_TIMEOUT_S = 10.0


def measure_stream(url: str, seconds: float) -> StreamStats | None:
    """Open a stream and read packets for `seconds` of wall time."""
    safe = redact_url(url)
    options = {"rtsp_transport": "tcp", "timeout": str(int(OPEN_TIMEOUT_S * 1_000_000))}
    samples: list[PacketSample] = []
    try:
        with av.open(url, mode="r", options=options, timeout=OPEN_TIMEOUT_S) as src:
            stream = src.streams.video[0]
            ctx = stream.codec_context
            start = time.monotonic()
            for pkt in src.demux(stream):
                if pkt.pts is None or pkt.time_base is None:
                    continue
                samples.append(PacketSample(float(pkt.pts * pkt.time_base), pkt.size, pkt.is_keyframe))
                if time.monotonic() - start >= seconds:
                    break
            return summarize(ctx.name, ctx.width, ctx.height, samples)
    except Exception as exc:
        logger.warning("cannot measure %s (%s)", safe, type(exc).__name__)
        return None


def camera_clock_offset(cam: CameraInfo, user: str, password: str) -> float | None:
    """Read only GET /ISAPI/System/time. One request, no retry."""
    url = f"http://{cam.host}/ISAPI/System/time"
    try:
        sent = datetime.now(UTC)
        reply = httpx.get(url, auth=httpx.DigestAuth(user, password), timeout=OPEN_TIMEOUT_S)
        received = datetime.now(UTC)
        if reply.status_code != 200:
            logger.warning("clock read on %s refused: HTTP %d", cam.name, reply.status_code)
            return None
        return clock_offset_s(parse_isapi_time(reply.text), sent, received)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("clock read on %s failed (%s)", cam.name, type(exc).__name__)
        return None


def recorder_env() -> tuple[str, str, str] | None:
    host = os.environ.get("SAMPATI_RECORDER_HOST")
    user = os.environ.get("SAMPATI_RECORDER_USER")
    password = os.environ.get("SAMPATI_RECORDER_PASSWORD")
    if host and user and password:
        return host, user, password
    return None


def run(seconds: float, out_dir: Path) -> Path:
    stream_rows: list[tuple[str, str, StreamStats | None]] = []
    clock_rows: list[tuple[str, str, float | None]] = []
    for cam in load_cameras():
        user, password = load_login(cam.id)
        for stream in ("sub", "main"):
            url = build_rtsp_url(cam, stream, user, password)
            logger.info("measuring %s %s %s", cam.name, stream, redact_url(url))
            stream_rows.append((cam.name, stream, measure_stream(url, seconds)))
        clock_rows.append((cam.name, cam.host, camera_clock_offset(cam, user, password)))
    login = recorder_env()
    if login is None:
        logger.info("recorder login not provided, skipped")
        recorder_lines: list[str] = []
    else:
        recorder_lines = probe_recorder(*login)
    day = datetime.now(UTC).strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"cameras-{day}.md"
    out.write_text(format_report(day, stream_rows, clock_rows, recorder_lines), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=20)
    args = parser.parse_args(argv)
    out = run(args.seconds, ROOT / "docs" / "benchmarks")
    logger.info("report written to %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

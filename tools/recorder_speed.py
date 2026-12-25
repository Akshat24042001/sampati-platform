"""Can the catch-up work on this recorder, and how fast? Read only, one login, no setting changed.

    python -m tools.recorder_speed [--hours 24]

Needs SAMPATI_RECORDER_HOST, _USER and _PASSWORD in local/dev.env (a view-only user). Prints which cameras
are on the recorder, how much is recorded, and how much faster than real time each pass runs.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from contracts.redact import install as install_redaction
from vision.catchup.plan import Span
from vision.config import VisionConfig, load_config
from vision.recorder.isapi import RecorderApi
from vision.recorder.rtsp import Login
from vision.recorder.video import RecorderConfig, RecorderVideo
from vision.sources.base import SourceError

logger = logging.getLogger("recorder_speed")
SCOUT = timedelta(minutes=5)
CLOSE = timedelta(minutes=1)
CLOSE_RATE = 2.0


def pass_line(video: RecorderVideo, camera: uuid.UUID, span: Span, rate: float | None) -> str:
    began = time.monotonic()
    times = [f.meta.ts for f in video.frames(camera, span, rate)]
    took = time.monotonic() - began
    name = "scout (key frames)" if rate is None else "close look"
    if not times:
        return f"  {name}: no pictures came"
    length = (span.end - span.start).total_seconds()
    widest = max((b - a).total_seconds() for a, b in pairwise(times)) if times[1:] else 0
    return (
        f"  {name}: {len(times)} pictures of {length:.0f} s in {took:.1f} s "
        f"({length / took:.1f} times real time), widest step {widest:.1f} s"
    )


def report(config: VisionConfig, hours: float) -> list[str]:
    login = Login(config.recorder_user, config.recorder_password)
    api = RecorderApi(config.recorder_host, login, 10.0)
    try:
        channels = api.channels()
    finally:
        api.close()
    cameras = {uuid.uuid4(): address for address in channels}
    video = RecorderVideo(RecorderConfig(config.recorder_host, login), cameras)
    end = datetime.now(UTC) - timedelta(minutes=10)
    lines = [f"{len(channels)} channels on the recorder"]
    for key, address in cameras.items():
        spans = video.spans(key, end - timedelta(hours=hours), end)
        total = sum((s.end - s.start).total_seconds() for s in spans) / 3600
        lines.append(
            f"camera at {address}: channel {channels[address]}, {total:.1f} of {hours:g} hours recorded"
        )
        long = [s for s in spans if s.end - s.start >= SCOUT]
        if long:
            first = long[-1].start
            lines.append(pass_line(video, key, Span(first, first + SCOUT), None))
            lines.append(pass_line(video, key, Span(first, first + CLOSE), CLOSE_RATE))
    return lines


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    install_redaction()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=24)
    args = parser.parse_args(argv)
    config = load_config()
    if not (config.recorder_host and config.recorder_user and config.recorder_password):
        logger.error("Set SAMPATI_RECORDER_HOST, _USER and _PASSWORD in local/dev.env first")
        return 1
    try:
        for line in report(config, args.hours):
            logger.info(line)
    except SourceError as exc:
        logger.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

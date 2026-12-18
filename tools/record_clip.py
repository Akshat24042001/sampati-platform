"""Copy a camera stream to an mp4 without re-encoding.

Usage: python -m tools.record_clip --camera "Office floor" --minutes 10 [--stream sub]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import av

from tools.camera_store import ROOT, CameraInfo, build_rtsp_url, find_camera, load_cameras, load_login
from vision.sources.base import redact_url

logger = logging.getLogger("record_clip")

CLIPS_DIR = ROOT / "tests" / "clips"
READ_TIMEOUT_S = 10.0


def clip_path(cam: CameraInfo, stream: str, now: datetime, folder: Path = CLIPS_DIR) -> Path:
    safe = cam.name.replace(" ", "_")
    return folder / f"{safe}_{stream}_{now.strftime('%Y%m%dT%H%M%SZ')}.mp4"


def remux(url: str, out_path: Path, seconds: float) -> tuple[int, float]:
    """Copy video packets for about `seconds` of wall time. Returns (packets, wall seconds)."""
    safe = redact_url(url)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    options = {"rtsp_transport": "tcp", "timeout": str(int(READ_TIMEOUT_S * 1_000_000))}
    packets = 0
    start = time.monotonic()
    try:
        with av.open(url, mode="r", options=options, timeout=READ_TIMEOUT_S) as src:
            in_stream = src.streams.video[0]
            with av.open(str(out_path), mode="w") as dst:
                out_stream = dst.add_stream_from_template(in_stream)
                for pkt in src.demux(in_stream):
                    if pkt.dts is None:
                        continue
                    pkt.stream = out_stream
                    dst.mux(pkt)
                    packets += 1
                    if time.monotonic() - start >= seconds:
                        break
    except Exception as exc:
        logger.error("recording from %s stopped (%s)", safe, type(exc).__name__)
    return packets, time.monotonic() - start


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera", required=True)
    parser.add_argument("--minutes", type=float, required=True)
    parser.add_argument("--stream", choices=["sub", "main"], default="sub")
    args = parser.parse_args(argv)
    cam = find_camera(load_cameras(), args.camera)
    user, password = load_login(cam.id)
    url = build_rtsp_url(cam, args.stream, user, password)
    out = clip_path(cam, args.stream, datetime.now(UTC))
    logger.info("recording %s for %.1f min to %s", redact_url(url), args.minutes, out)
    packets, wall = remux(url, out, args.minutes * 60)
    logger.info("done: %d packets in %.1f s, file %s", packets, wall, out)
    return 0 if packets else 1


if __name__ == "__main__":
    sys.exit(main())

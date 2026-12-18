"""Run a video clip through the pipeline and write per-block counts for scoring (SPEC A3).

Output in --out: predicted.csv, hand_count.csv (blank), frames/ (clean middle frames to count
from) and annotated/ (boxes and track ids on every 10th block).
"""

from __future__ import annotations

import argparse
import csv
import logging
import math
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from contracts.vision import Point, ZoneDef
from tools.label_template import HEADER, make_rows
from vision.detect.base import Detector
from vision.health.checker import HealthChecker
from vision.pipeline import FrameResult, Pipeline
from vision.sources.pyav_source import PyAVSource
from vision.track.bytetrack import ByteTrackTracker
from vision.zones.counter import ZoneCounter

log = logging.getLogger("run_clip")

ROOT = Path(__file__).resolve().parent.parent
CLIP_START = datetime(2026, 1, 1, tzinfo=UTC)
PREDICTED_HEADER = ["block_start_s", "block_end_s", "zone_id", "count"]
# Same as the shipped defaults in docs/SETTINGS.md (camera.checks_per_second, count.smoothing_seconds).
DEFAULT_CHECKS_PER_SECOND = 2.0
DEFAULT_SMOOTHING_SECONDS = 3.0
ANNOTATE_EVERY = 10
FULL_VIEW = "full_view"


def full_view_zone(camera_id: str) -> ZoneDef:
    corners = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    return ZoneDef(
        zone_id=FULL_VIEW,
        name="Full view",
        polygon=tuple(Point(x=x, y=y) for x, y in corners),
        camera_ids=(camera_id,),
        min_people=0,
    )


def load_zones(path: Path | None, camera_id: str) -> list[ZoneDef]:
    if path is None:
        return [full_view_zone(camera_id)]
    import json

    raw = json.loads(path.read_text(encoding="utf-8"))
    return [ZoneDef.model_validate(item) for item in raw]


def pick_middle_frames(
    results: Sequence[FrameResult], block: int, duration: int
) -> dict[int, tuple[FrameResult, float]]:
    """For each block index: the first frame at or after the block's middle second, as (result, mid)."""
    picked: dict[int, tuple[FrameResult, float]] = {}
    for res in results:
        t = (res.frame.meta.ts - CLIP_START).total_seconds()
        index = int(t // block)
        if index in picked or index * block >= duration:
            continue
        mid = (index * block + min((index + 1) * block, duration)) / 2
        if t >= mid:
            picked[index] = (res, mid)
    return picked


def predicted_rows(
    picked: dict[int, tuple[FrameResult, float]], rows: list[list[str]], block: int
) -> list[list[str]]:
    """Predicted CSV rows in the template's order. Blank count means Unknown."""
    out: list[list[str]] = []
    for start_s, end_s, zone_id, _ in rows:
        hit = picked.get(int(start_s) // block)
        count = ""
        if hit is not None:
            for zc in hit[0].counts:
                if zc.zone_id == zone_id and zc.count is not None:
                    count = str(zc.count)
        out.append([start_s, end_s, zone_id, count])
    return out


def _write_csv(path: Path, header: list[str], rows: Sequence[Sequence[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def write_hand_template(path: Path, rows: Sequence[Sequence[str]]) -> bool:
    """Write the blank hand count sheet only when none exists, so a re-run never wipes a filled count."""
    if path.exists():
        log.info("kept existing %s", path.name)
        return False
    _write_csv(path, HEADER, rows)
    return True


def _save(path: Path, image: np.ndarray[Any, Any]) -> None:
    cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR))


def draw_tracks(res: FrameResult) -> np.ndarray[Any, Any]:
    image = res.frame.image.copy()
    h, w = image.shape[:2]
    for track in res.tracks:
        b = track.box
        p1, p2 = (int(b.x1 * w), int(b.y1 * h)), (int(b.x2 * w), int(b.y2 * h))
        cv2.rectangle(image, p1, p2, (0, 255, 0), 2)
        cv2.putText(image, f"#{track.track_id}", (p1[0], max(p1[1] - 6, 12)), 0, 0.7, (255, 255, 0), 2)
    return image


def write_pictures(out: Path, picked: dict[int, tuple[FrameResult, float]], block: int) -> None:
    (out / "frames").mkdir(parents=True, exist_ok=True)
    (out / "annotated").mkdir(parents=True, exist_ok=True)
    for index, (res, mid) in sorted(picked.items()):
        stamp = f"{int(mid) // 60:02d}-{int(mid) % 60:02d}"
        name = f"block_{index:03d}_{stamp}.jpg"
        _save(out / "frames" / name, res.frame.image)
        if index % ANNOTATE_EVERY == 0:
            _save(out / "annotated" / name, draw_tracks(res))


def run(
    clip: Path,
    camera_id: str,
    detector: Detector,
    zones: list[ZoneDef],
    block: int,
    out: Path,
    checks_per_second: float = DEFAULT_CHECKS_PER_SECOND,
    smoothing_seconds: float = DEFAULT_SMOOTHING_SECONDS,
) -> tuple[int, int]:
    """Returns (frames, unknown blocks)."""
    source = PyAVSource(str(clip), camera_id, checks_per_second, start_time=CLIP_START)
    counters = [ZoneCounter(zone, smoothing_seconds) for zone in zones]
    pipeline = Pipeline(source, HealthChecker(camera_id), detector, ByteTrackTracker(), counters)
    results = list(pipeline.run())
    if not results:
        raise SystemExit("no frames decoded")
    last = (results[-1].frame.meta.ts - CLIP_START).total_seconds()
    duration = max(1, math.ceil(last))
    rows = make_rows(duration, [z.zone_id for z in zones], block)
    picked = pick_middle_frames(results, block, duration)
    out.mkdir(parents=True, exist_ok=True)
    predicted = predicted_rows(picked, rows, block)
    _write_csv(out / "predicted.csv", PREDICTED_HEADER, predicted)
    write_hand_template(out / "hand_count.csv", rows)
    write_pictures(out, picked, block)
    return len(results), sum(1 for r in predicted if r[3] == "")


def build_detector(model: str, provider: str) -> Detector:
    from vision.detect.onnx_detector import OnnxDetector

    providers = (
        ["CUDAExecutionProvider", "CPUExecutionProvider"] if provider == "cuda" else ["CPUExecutionProvider"]
    )
    return OnnxDetector.from_manifest(ROOT / "models" / "manifest.json", model, providers)  # type: ignore[arg-type]


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clip", required=True, type=Path)
    p.add_argument("--camera-id", required=True)
    p.add_argument("--model", choices=["nano", "small"], default="nano")
    p.add_argument("--provider", choices=["cuda", "cpu"], default="cuda")
    p.add_argument("--zones", type=Path)
    p.add_argument("--block-seconds", type=int, default=10)
    p.add_argument("--checks-per-second", type=float, default=DEFAULT_CHECKS_PER_SECOND)
    p.add_argument("--smoothing-seconds", type=float, default=DEFAULT_SMOOTHING_SECONDS)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    if args.block_seconds <= 0:
        p.error("--block-seconds must be positive")
    if args.checks_per_second <= 0 or args.smoothing_seconds <= 0:
        p.error("--checks-per-second and --smoothing-seconds must be positive")
    started = time.perf_counter()
    detector = build_detector(args.model, args.provider)
    frames, unknown = run(
        args.clip,
        args.camera_id,
        detector,
        load_zones(args.zones, args.camera_id),
        args.block_seconds,
        args.out,
        args.checks_per_second,
        args.smoothing_seconds,
    )
    log.info(
        "%d frames in %.1f s, provider %s, %d Unknown rows",
        frames,
        time.perf_counter() - started,
        detector.provider,
        unknown,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

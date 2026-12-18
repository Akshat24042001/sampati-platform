"""Measure decode, preprocessing and inference time per model and provider (SPEC R17, blueprint 2.4).

Writes docs/benchmarks/<date>-detector.md. Rows from other virtualenvs (OpenVINO) are merged
with --merge-json; --results-json saves this run's rows for that.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import statistics
import sys
import time
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import av
import numpy as np

logger = logging.getLogger("benchmark")

ROOT = Path(__file__).resolve().parent.parent
TARGET_MS = 15.0
STREAM_FPS = 25
CHECKS_PER_SECOND = 5
PROVIDER_NAMES = {
    "cuda": ["CUDAExecutionProvider", "CPUExecutionProvider"],
    "cpu": ["CPUExecutionProvider"],
    "openvino": ["OpenVINOExecutionProvider", "CPUExecutionProvider"],
}


def median(values: Sequence[float]) -> float:
    return statistics.median(values)


def p95(values: Sequence[float]) -> float:
    """Nearest-rank 95th percentile."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def cameras_that_fit(
    decode_cpu_s_per_s: float, check_ms: float, cores: int, checks_per_s: int
) -> tuple[int, int]:
    """(limited by decode CPU, limited by one detector doing checks one at a time)."""
    by_decode = int(cores / decode_cpu_s_per_s) if decode_cpu_s_per_s > 0 else 0
    by_detector = int(1000.0 / (checks_per_s * check_ms)) if check_ms > 0 else 0
    return by_decode, by_detector


def decode_cost(clip: Path, frames: int, threaded: bool) -> dict[str, float]:
    """Decode `frames` consecutive frames; wall and CPU ms per frame, plus RGB conversion ms."""
    with av.open(str(clip)) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO" if threaded else "NONE"
        if not threaded:
            stream.thread_count = 1
        it = container.decode(stream)
        last = None
        for _ in range(10):  # warm-up
            last = next(it)
        wall0, cpu0 = time.perf_counter(), time.process_time()
        for _ in range(frames):
            last = next(it)
        wall = (time.perf_counter() - wall0) * 1000 / frames
        cpu = (time.process_time() - cpu0) * 1000 / frames
        assert last is not None
        conv = []
        for _ in range(20):
            t0 = time.perf_counter()
            last.to_ndarray(format="rgb24")
            conv.append((time.perf_counter() - t0) * 1000)
    return {"wall_ms": wall, "cpu_ms": cpu, "convert_ms": median(conv)}


def load_frames(clip: Path, count: int, step: int = 5) -> list[Any]:
    out: list[Any] = []
    with av.open(str(clip)) as container:
        for i, frame in enumerate(container.decode(video=0)):
            if i % step == 0:
                out.append(np.asarray(frame.to_ndarray(format="rgb24"), dtype=np.uint8))
            if len(out) == count + 5:
                break
    return out


def time_detector(model: str, provider: str, images: list[Any]) -> dict[str, Any]:
    if provider == "openvino":
        import openvino  # type: ignore[import-not-found,unused-ignore]  # noqa: F401  # registers the OpenVINO DLL folder before onnxruntime loads
    from vision.detect.onnx_detector import OnnxDetector

    det = OnnxDetector.from_manifest(ROOT / "models" / "manifest.json", model, PROVIDER_NAMES[provider])  # type: ignore[arg-type]
    session, name = det._session, det._input_name
    for image in images[:5]:  # warm-up
        det.detect(image)
    pre, inf, tot = [], [], []
    for image in images[5:]:
        t0 = time.perf_counter()
        tensor = det._preprocess(image)
        t1 = time.perf_counter()
        session.run(["dets", "labels"], {name: tensor})
        t2 = time.perf_counter()
        det.detect(image)
        t3 = time.perf_counter()
        pre.append((t1 - t0) * 1000)
        inf.append((t2 - t1) * 1000)
        tot.append((t3 - t2) * 1000)
    return {
        "model": model,
        "provider": provider,
        "active": det.provider,
        "pre": [median(pre), p95(pre)],
        "inf": [median(inf), p95(inf)],
        "total": [median(tot), p95(tot)],
    }


def _decode_section(decode: dict[str, dict[str, float]]) -> tuple[list[str], dict[str, float]]:
    lines = ["## Decode (every frame must be decoded, even when checking 5 per second)", ""]
    lines += [
        "| Mode | Wall ms/frame | CPU ms/frame | RGB convert ms | CPU s per video s per camera |",
        "|---|---|---|---|---|",
    ]
    per_s: dict[str, float] = {}
    for label, key in (("single thread", "single"), ("PyAV threading", "threaded")):
        d = decode[key]
        per_s[label] = (STREAM_FPS * d["cpu_ms"] + CHECKS_PER_SECOND * d["convert_ms"]) / 1000
        lines.append(
            f"| {label} | {d['wall_ms']:.1f} | {d['cpu_ms']:.1f} "
            f"| {d['convert_ms']:.1f} | {per_s[label]:.2f} |"
        )
    return lines, per_s


def _pair(values: list[float]) -> str:
    return f"{values[0]:.1f} / {values[1]:.1f}"


def _detector_section(rows: list[dict[str, Any]], best_decode: float, cores: int) -> list[str]:
    lines = ["## Detector (ms per check, median / p95)", ""]
    lines += [
        "| Model | Provider | Preprocess | Inference | Total | Cameras by decode CPU "
        "| Cameras by detector | Fit | Within 15 ms |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        by_decode, by_det = cameras_that_fit(best_decode, r["total"][0], cores, CHECKS_PER_SECOND)
        ok = "yes" if r["total"][0] <= TARGET_MS else "no"
        lines.append(
            f"| {r['model']} | {r['active']} | {_pair(r['pre'])} | {_pair(r['inf'])} | {_pair(r['total'])} "
            f"| {by_decode} | {by_det} | {min(by_decode, by_det)} | {ok} |"
        )
    return lines


def render(rows: list[dict[str, Any]], decode: dict[str, dict[str, float]], cores: int, frames: int) -> str:
    lines = [f"# Detector benchmark {date.today().isoformat()}", ""]
    lines += [f"Clip: HEVC 1080p {STREAM_FPS} fps. {cores} CPU threads. {frames} timed checks per row.", ""]
    decode_lines, per_s = _decode_section(decode)
    lines += [*decode_lines, "", *_detector_section(rows, min(per_s.values()), cores)]
    lines += [
        "",
        f"Target: {TARGET_MS:.0f} ms per check (blueprint 2.4). Capacity assumes {CHECKS_PER_SECOND} checks "
        "per second per camera, the cheaper decode mode, and one detector running checks one at a time.",
        "",
        "## Conclusion",
        "",
        "Write the conclusion by hand after the run.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clip", required=True, type=Path)
    p.add_argument("--frames", type=int, default=60)
    p.add_argument("--decode-frames", type=int, default=250)
    p.add_argument("--models", default="nano,small")
    p.add_argument("--providers", default="cuda,cpu")
    p.add_argument("--results-json", type=Path)
    p.add_argument("--merge-json", type=Path, action="append", default=[])
    p.add_argument("--report", type=Path, help="write the markdown report here")
    args = p.parse_args(argv)
    decode = {
        "single": decode_cost(args.clip, args.decode_frames, False),
        "threaded": decode_cost(args.clip, args.decode_frames, True),
    }
    logger.info("decode %s", decode)
    images = load_frames(args.clip, args.frames)
    rows: list[dict[str, Any]] = []
    for path in args.merge_json:
        rows += json.loads(path.read_text(encoding="utf-8"))["rows"]
    for provider in args.providers.split(","):
        for model in args.models.split(","):
            row = time_detector(model, provider, images)
            logger.info("%s", row)
            rows.append(row)
    if args.results_json:
        args.results_json.write_text(json.dumps({"rows": rows, "decode": decode}), encoding="utf-8")
    if args.report:
        args.report.write_text(render(rows, decode, os.cpu_count() or 1, args.frames), encoding="utf-8")
        logger.info("wrote %s", args.report)
    return 0


if __name__ == "__main__":
    sys.exit(main())

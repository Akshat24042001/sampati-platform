"""Real model tests: match the PyTorch reference detections. Need the gitignored model and clip."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import av
import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped,unused-ignore]
import pytest
from numpy.typing import NDArray

from contracts.vision import Box, Detection
from vision.detect.onnx_detector import OnnxDetector

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "models" / "manifest.json"
CLIP = ROOT / "tests" / "clips" / "people-walking.mp4"
FIXTURES = ROOT / "tests" / "fixtures"
CPU = ["CPUExecutionProvider"]
CUDA = ["CUDAExecutionProvider", "CPUExecutionProvider"]
REFERENCE_THRESHOLD = 0.3
MUST_MATCH_SCORE = 0.35
MIN_IOU = 0.95
SCORE_TOLERANCE = 0.02
COUNT_TOLERANCE = 1
SIZES: tuple[Literal["nano", "small"], ...] = ("nano", "small")


def _iou(a: Box, b: list[float]) -> float:
    ix = max(0.0, min(a.x2, b[2]) - max(a.x1, b[0]))
    iy = max(0.0, min(a.y2, b[3]) - max(a.y1, b[1]))
    inter = ix * iy
    union = (a.x2 - a.x1) * (a.y2 - a.y1) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union


def _frames(indices: list[int]) -> dict[int, NDArray[np.uint8]]:
    wanted: set[int] = set(indices)
    out: dict[int, NDArray[np.uint8]] = {}
    with av.open(str(CLIP)) as container:
        for i, frame in enumerate(container.decode(video=0)):
            if i in wanted:
                out[i] = np.asarray(frame.to_ndarray(format="rgb24"), dtype=np.uint8)
    return out


def _need(size: str) -> dict[str, Any]:
    reference = FIXTURES / f"rfdetr_reference_{size}.json"
    needed = [MANIFEST, CLIP, reference, ROOT / "models" / f"rfdetr-{size}.onnx"]
    missing = [p.name for p in needed if not p.is_file()]
    if missing:
        pytest.skip(f"missing gitignored files: {missing}")
    data: dict[str, Any] = json.loads(reference.read_text(encoding="utf-8"))
    return data


def _check_matches(detections: list[Detection], people: list[dict[str, Any]]) -> None:
    free = list(detections)
    for ref in sorted(people, key=lambda p: -p["score"]):
        best = max(free, key=lambda d: _iou(d.box, ref["xyxy"]), default=None)
        matched = best is not None and _iou(best.box, ref["xyxy"]) >= MIN_IOU
        if ref["score"] >= MUST_MATCH_SCORE:
            assert best is not None, f"no detection left for reference {ref}"
            assert matched, f"reference {ref} best iou {_iou(best.box, ref['xyxy']):.3f}"
            assert abs(best.confidence - ref["score"]) <= SCORE_TOLERANCE
        if matched and best is not None:
            free.remove(best)
    assert abs(len(detections) - len(people)) <= COUNT_TOLERANCE


def _run(size: Literal["nano", "small"], providers: list[str]) -> OnnxDetector:
    return OnnxDetector.from_manifest(MANIFEST, size, providers, REFERENCE_THRESHOLD, 0.0)


@pytest.mark.parametrize("size", SIZES)
def test_cpu_matches_reference(size: Literal["nano", "small"]) -> None:
    data = _need(size)
    detector = _run(size, CPU)
    assert detector.provider == "CPUExecutionProvider"
    frames = _frames([f["index"] for f in data["frames"]])
    seen = 0
    for entry in data["frames"]:
        _check_matches(detector.detect(frames[entry["index"]]), entry["people"])
        seen += len(entry["people"])
    assert seen > 0, "reference has no people, test proves nothing"


@pytest.mark.skipif("CUDAExecutionProvider" not in ort.get_available_providers(), reason="no CUDA provider")
def test_cuda_runs_on_gpu_and_matches_reference() -> None:
    data = _need("nano")
    detector = _run("nano", CUDA)
    assert detector.provider == "CUDAExecutionProvider"
    frames = _frames([f["index"] for f in data["frames"]])
    for entry in data["frames"]:
        _check_matches(detector.detect(frames[entry["index"]]), entry["people"])

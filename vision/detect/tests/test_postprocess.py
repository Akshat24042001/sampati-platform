"""Unit tests for postprocess, the fake and manifest checks (no model needed)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from contracts.vision import Box, Detection
from vision.detect.base import Detector
from vision.detect.fake import FakeDetector
from vision.detect.onnx_detector import ModelFileError, OnnxDetector, postprocess

PERSON = 1
CLASSES = 4
HIGH = 4.0  # sigmoid ~0.982
LOW = -4.0


def _raw(rows: list[tuple[tuple[float, float, float, float], float]]) -> tuple[np.ndarray, np.ndarray]:
    boxes = np.array([r[0] for r in rows], dtype=np.float32)
    logits = np.full((len(rows), CLASSES), LOW, dtype=np.float32)
    for i, (_, logit) in enumerate(rows):
        logits[i, PERSON] = logit
    return boxes, logits


def test_cxcywh_to_xyxy() -> None:
    boxes, logits = _raw([((0.5, 0.5, 0.2, 0.4), HIGH)])
    (det,) = postprocess(boxes, logits, PERSON, 0.5, 0.0)
    assert (det.box.x1, det.box.y1, det.box.x2, det.box.y2) == pytest.approx((0.4, 0.3, 0.6, 0.7))
    assert det.confidence == pytest.approx(1 / (1 + np.exp(-HIGH)))


def test_confidence_threshold_and_other_classes() -> None:
    boxes, logits = _raw([((0.5, 0.5, 0.2, 0.4), 0.0), ((0.2, 0.5, 0.2, 0.4), HIGH)])
    assert len(postprocess(boxes, logits, PERSON, 0.5, 0.0)) == 2  # sigmoid(0) = 0.5 is kept
    assert len(postprocess(boxes, logits, PERSON, 0.6, 0.0)) == 1
    logits[:, 0] = 9.0  # a different class scoring high must not matter
    assert len(postprocess(boxes, logits, PERSON, 0.99, 0.0)) == 0


def test_min_height_drops_small_boxes() -> None:
    boxes, logits = _raw([((0.5, 0.5, 0.2, 0.05), HIGH), ((0.2, 0.5, 0.2, 0.2), HIGH)])
    result = postprocess(boxes, logits, PERSON, 0.5, 0.1)
    assert len(result) == 1
    assert result[0].box.y2 - result[0].box.y1 == pytest.approx(0.2)


def test_clamped_to_frame_and_degenerate_dropped() -> None:
    boxes, logits = _raw(
        [((0.95, 0.95, 0.3, 0.3), HIGH), ((1.4, 0.5, 0.1, 0.2), HIGH), ((0.5, 0.5, 0.0, 0.2), HIGH)]
    )
    (det,) = postprocess(boxes, logits, PERSON, 0.5, 0.0)
    assert (det.box.x2, det.box.y2) == (1.0, 1.0)
    assert det.box.x1 == pytest.approx(0.8)


def test_sorted_best_first() -> None:
    boxes, logits = _raw([((0.2, 0.5, 0.1, 0.2), 1.0), ((0.5, 0.5, 0.1, 0.2), 3.0)])
    result = postprocess(boxes, logits, PERSON, 0.5, 0.0)
    assert result[0].confidence > result[1].confidence


def _det(x: float) -> Detection:
    return Detection(box=Box(x1=x, y1=0.1, x2=x + 0.1, y2=0.5), confidence=0.9)


def test_fake_detector_follows_script_then_repeats() -> None:
    fake: Detector = FakeDetector([[_det(0.1)], [], [_det(0.5), _det(0.7)]])
    image = np.zeros((4, 4, 3), dtype=np.uint8)
    assert [len(fake.detect(image)) for _ in range(5)] == [1, 0, 2, 2, 2]
    assert fake.provider == "FakeProvider"


def test_fake_detector_needs_a_script() -> None:
    with pytest.raises(ValueError):
        FakeDetector([])


def _manifest(tmp_path: Path, sha: str) -> Path:
    (tmp_path / "m.onnx").write_bytes(b"not a model")
    entry = {"file": "m.onnx", "sha256": sha, "input_height": 8, "person_class_index": 1}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"models": {"nano": entry}}), encoding="utf-8")
    return manifest


def test_sha_mismatch_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(ModelFileError, match="does not match manifest"):
        OnnxDetector.from_manifest(_manifest(tmp_path, "0" * 64), "nano")


def test_missing_model_file_fails_clearly(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path, "0" * 64)
    (tmp_path / "m.onnx").unlink()
    with pytest.raises(ModelFileError, match="not found"):
        OnnxDetector.from_manifest(manifest, "nano")

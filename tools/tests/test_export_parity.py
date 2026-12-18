"""ONNX raw outputs must match PyTorch raw outputs. Runs in .venv-export only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("torch")

from tools.export_model import MODELS_DIR, SIZES, load_detector, sha256_of
from tools.make_reference import raw_compare, read_frames

ROOT = Path(__file__).resolve().parents[2]
CLIP = ROOT / "tests" / "clips" / "people-walking.mp4"


@pytest.mark.parametrize("size", list(SIZES))
def test_onnx_matches_pytorch(size: str) -> None:
    onnx_path = MODELS_DIR / f"rfdetr-{size}.onnx"
    if not onnx_path.exists() or not CLIP.exists():
        pytest.skip("run tools/export_model.py and tools/fetch_test_clip.py first")
    manifest = json.loads((MODELS_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert sha256_of(onnx_path) == manifest["models"][size]["sha256"]
    _, frames = read_frames(CLIP)
    assert len(frames) == 20
    rows = raw_compare(load_detector(size), frames, onnx_path)
    assert all(r["confident_queries"] > 0 for r in rows)
    assert max(r["max_box_error_px"] for r in rows) < 1.0
    assert max(r["max_score_error"] for r in rows) < 0.01

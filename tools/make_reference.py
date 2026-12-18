"""Write rfdetr PyTorch reference detections and an ONNX-vs-PyTorch raw comparison.

Runs only in .venv-export. Output: tests/fixtures/rfdetr_reference_<size>.json
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from tools.export_model import MEAN, MODELS_DIR, PERSON_CLASS_INDEX, SIZES, STD, load_detector
from tools.fetch_test_clip import fetch

logger = logging.getLogger("make_reference")

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
FRAME_COUNT = 20
THRESHOLD = 0.3


def read_frames(clip: Path, count: int = FRAME_COUNT) -> tuple[list[int], list[Any]]:
    """Decode the clip and keep `count` evenly spaced RGB frames (indices, uint8 HxWx3 arrays)."""
    import av  # type: ignore[import-not-found,unused-ignore]

    with av.open(str(clip)) as container:
        all_frames = [f.to_ndarray(format="rgb24") for f in container.decode(video=0)]
    total = len(all_frames)
    indices = [int(i * (total - 1) / (count - 1)) for i in range(count)]
    return indices, [all_frames[i] for i in indices]


def preprocess(frame: Any, size_px: int) -> Any:
    """Same steps as rfdetr _prediction/core.py lines 1715-1722. Returns a 1x3xSxS float tensor."""
    import torch  # type: ignore[import-not-found,unused-ignore]
    import torchvision.transforms.functional as tvf  # type: ignore[import-not-found,unused-ignore]

    tensor = torch.from_numpy(frame).permute(2, 0, 1).float() / 255.0
    resized = tvf.resize(tensor, [size_px, size_px], antialias=False)
    mean = torch.tensor(MEAN).view(3, 1, 1)
    std = torch.tensor(STD).view(3, 1, 1)
    return ((resized - mean) / std).unsqueeze(0)


def raw_compare(detector: Any, frames: list[Any], onnx_path: Path) -> list[dict[str, Any]]:
    """Per frame ONNX vs PyTorch raw error (input-size px, scores) on confident queries."""
    import numpy as np
    import onnxruntime as ort  # type: ignore[import-not-found,unused-ignore]
    import torch  # type: ignore[import-not-found,unused-ignore]

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    torch_model = detector.model.model.eval().cpu()
    side = int(session.get_inputs()[0].shape[2])
    rows = []
    for frame in frames:
        tensor = preprocess(frame, side)
        with torch.no_grad():
            out = torch_model(tensor)
        ref_boxes = out["pred_boxes"].numpy()
        ref_scores = 1 / (1 + np.exp(-out["pred_logits"].numpy()))
        boxes, logits = session.run(["dets", "labels"], {"input": tensor.numpy()})
        scores = 1 / (1 + np.exp(-logits))
        # Only queries PyTorch scores above THRESHOLD matter. A few near-tie background queries
        # can pick a different encoder proposal in ONNX and differ wildly; they never become detections.
        keep = ref_scores.max(-1)[0] > THRESHOLD
        box_err = np.abs(boxes - ref_boxes)[0].max(-1)
        rows.append(
            {
                "confident_queries": int(keep.sum()),
                "max_box_error_px": float(box_err[keep].max() * side),
                "max_score_error": float(np.abs(scores - ref_scores)[0][keep].max()),
                "all_queries_diverging_over_1px": int((box_err * side > 1).sum()),
            }
        )
    return rows


def person_boxes(detector: Any, frame: Any) -> list[dict[str, Any]]:
    """rfdetr's own predict, person only, as normalised 0-1 xyxy."""
    height, width = frame.shape[:2]
    det = detector.predict(frame, threshold=THRESHOLD, include_source_image=False)
    people = []
    for box, score, class_id in zip(det.xyxy, det.confidence, det.class_id, strict=True):
        if int(class_id) == PERSON_CLASS_INDEX:
            x1, y1, x2, y2 = (float(v) for v in box)
            people.append(
                {
                    "xyxy": [round(v, 5) for v in (x1 / width, y1 / height, x2 / width, y2 / height)],
                    "score": round(float(score), 5),
                }
            )
    return people


def make(size: str, clip: Path, out_dir: Path) -> Path:
    """Write the fixture for one size."""
    detector = load_detector(size)
    indices, frames = read_frames(clip)
    onnx_path = MODELS_DIR / f"rfdetr-{size}.onnx"
    comparison = raw_compare(detector, frames, onnx_path)
    data = {
        "model": f"rfdetr-{size}",
        "threshold": THRESHOLD,
        "clip": clip.name,
        "frame_size": [int(frames[0].shape[1]), int(frames[0].shape[0])],
        "frames": [
            {"index": i, "people": person_boxes(detector, f), "raw": c}
            for i, f, c in zip(indices, frames, comparison, strict=True)
        ],
        "raw_summary": {
            "max_box_error_px": max(c["max_box_error_px"] for c in comparison),
            "max_score_error": max(c["max_score_error"] for c in comparison),
        },
    }
    path = out_dir / f"rfdetr_reference_{size}.json"
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    logger.info("%s: %s", path.name, data["raw_summary"])
    return path


def main() -> None:
    """Command line entry."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sizes", nargs="*", choices=list(SIZES))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    clip = fetch()
    for size in args.sizes or list(SIZES):
        make(size, clip, FIXTURES)


if __name__ == "__main__":
    main()

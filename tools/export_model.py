"""Export RF-DETR Nano and Small to ONNX and write models/manifest.json.

Runs only in the separate export environment (.venv-export, see README and D4).
torch and rfdetr are imported inside functions so the main venv can type-check this file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import tempfile
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

logger = logging.getLogger("export_model")

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
# Optional local copy of the checkpoints (md5 checked by rfdetr). Use it when Python's TLS
# cannot reach repo.roboflow.com: fetch with curl, see README.
WEIGHTS_DIR = ROOT / ".venv-export" / "weights"
OPSET = 17
# Read from rfdetr 1.13.2: detr.py lines 826-827 (means/stds), _prediction/core.py line 1715
# (F.resize bilinear, antialias=False, square stretch, no letterbox) and line 1722 (sub then div).
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
RESIZE = "bilinear, half-pixel centres, antialias=False, stretch to square (no letterbox)"
# COCO category ids are sparse (rfdetr assets/coco_classes.py line 9: 1 = person) and the
# logit slot equals the category id for the pretrained checkpoints.
PERSON_CLASS_INDEX = 1
SIZES: dict[str, str] = {"nano": "RFDETRNano", "small": "RFDETRSmall"}


def load_detector(size: str) -> Any:
    """Build the pretrained rfdetr detector for a size name."""
    import rfdetr  # type: ignore[import-not-found,unused-ignore]

    local = WEIGHTS_DIR / f"rf-detr-{size}.pth"
    if local.exists():
        return getattr(rfdetr, SIZES[size])(pretrain_weights=str(local))
    return getattr(rfdetr, SIZES[size])()


def sha256_of(path: Path) -> str:
    """Hex sha256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def describe_onnx(path: Path) -> tuple[list[int], list[dict[str, Any]]]:
    """Return the input shape and the output names and shapes of an ONNX file."""
    import onnx  # type: ignore[import-not-found,unused-ignore]

    graph = onnx.load(str(path)).graph

    def dims(value: Any) -> list[Any]:
        return [d.dim_value if d.dim_value else d.dim_param for d in value.type.tensor_type.shape.dim]

    return dims(graph.input[0]), [{"name": o.name, "shape": dims(o)} for o in graph.output]


def export_one(size: str, out_dir: Path) -> dict[str, Any]:
    """Export one size and return its manifest entry."""
    import torch  # type: ignore[import-not-found,unused-ignore]

    target = out_dir / f"rfdetr-{size}.onnx"
    with tempfile.TemporaryDirectory() as tmp:
        produced = Path(load_detector(size).export(output_dir=tmp, opset_version=OPSET, verbose=False))
        logger.info("rfdetr wrote %s", produced)
        shutil.copyfile(produced, target)
    input_shape, outputs = describe_onnx(target)
    return {
        "file": target.name,
        "sha256": sha256_of(target),
        "size_bytes": target.stat().st_size,
        "input_name": "input",
        "input_shape": input_shape,
        "input_height": input_shape[2],
        "input_width": input_shape[3],
        "opset": OPSET,
        "normalisation_mean": MEAN,
        "normalisation_std": STD,
        "pixel_scale": "0-1 RGB float32 before mean/std",
        "resize": RESIZE,
        "outputs": outputs,
        "box_format": "cxcywh normalised 0-1 (output 'dets'); class logits in 'labels', sigmoid per class",
        "person_class_index": PERSON_CLASS_INDEX,
        "rfdetr_version": metadata.version("rfdetr"),
        "torch_version": torch.__version__,
        "export_date": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def main() -> None:
    """Export the requested sizes and write the manifest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sizes", nargs="*", choices=list(SIZES))
    parser.add_argument("--out", type=Path, default=MODELS_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.out / "manifest.json"
    manifest: dict[str, Any] = {"models": {}}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for size in args.sizes or list(SIZES):
        manifest["models"][size] = export_one(size, args.out)
        logger.info("exported %s", size)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logger.info("wrote %s", manifest_path)


if __name__ == "__main__":
    main()

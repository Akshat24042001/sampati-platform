"""RF-DETR ONNX person detector (decision D4a: stretch resize, ImageNet mean/std, no NMS)."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, Self

import cv2
import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped,unused-ignore]
from numpy.typing import NDArray

from contracts.vision import Box, Detection, Thing, ThingKind

logger = logging.getLogger(__name__)

_HASH_CHUNK = 1 << 20
_DEFAULT_PROVIDERS = ("CUDAExecutionProvider", "CPUExecutionProvider")
_DEFAULT_MIN_CONFIDENCE = 0.5
_DEFAULT_MIN_HEIGHT_FRACTION = 0.03
# Output column = COCO category id (the same numbering that puts "person" at 1).
THING_CLASSES: dict[int, tuple[ThingKind, str]] = {
    3: ("vehicle", "car"),
    4: ("vehicle", "motorcycle"),
    6: ("vehicle", "bus"),
    8: ("vehicle", "truck"),
    17: ("animal", "cat"),
    18: ("animal", "dog"),
    19: ("animal", "horse"),
    20: ("animal", "sheep"),
    21: ("animal", "cow"),
}


class ModelFileError(Exception):
    """Model file missing or not the one the manifest names."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def postprocess(
    boxes: NDArray[np.float32],
    logits: NDArray[np.float32],
    person_class_index: int,
    min_confidence: float,
    min_height_fraction: float,
) -> list[Detection]:
    """Turn raw outputs (Q x 4 cxcywh, Q x C logits) into person detections, best first."""
    scores = 1.0 / (1.0 + np.exp(-logits[:, person_class_index].astype(np.float64)))
    found: list[Detection] = []
    for index in np.flatnonzero(scores >= min_confidence):
        cx, cy, w, h = (float(v) for v in boxes[index])
        x1, y1 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x2, y2 = min(1.0, cx + w / 2), min(1.0, cy + h / 2)
        if x2 <= x1 or y2 <= y1 or (y2 - y1) < min_height_fraction:
            continue
        found.append(
            Detection(box=Box(x1=x1, y1=y1, x2=x2, y2=y2), confidence=min(1.0, float(scores[index])))
        )
    found.sort(key=lambda d: d.confidence, reverse=True)
    return found


def postprocess_things(
    boxes: NDArray[np.float32],
    logits: NDArray[np.float32],
    min_confidence: float,
    min_height_fraction: float,
) -> list[Thing]:
    """Vehicles and animals. One box is one thing: its best class wins, so a truck is not also a car."""
    columns = np.asarray(sorted(THING_CLASSES), dtype=np.int64)
    scores = 1.0 / (1.0 + np.exp(-logits[:, columns].astype(np.float64)))
    best = scores.argmax(axis=1)
    top = scores[np.arange(len(best)), best]
    found: list[Thing] = []
    for index in np.flatnonzero(top >= min_confidence):
        cx, cy, w, h = (float(v) for v in boxes[index])
        x1, y1 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x2, y2 = min(1.0, cx + w / 2), min(1.0, cy + h / 2)
        if x2 <= x1 or y2 <= y1 or (y2 - y1) < min_height_fraction:
            continue
        kind, label = THING_CLASSES[int(columns[best[index]])]
        box = Box(x1=x1, y1=y1, x2=x2, y2=y2)
        found.append(Thing(box=box, confidence=min(1.0, float(top[index])), kind=kind, label=label))
    found.sort(key=lambda t: t.confidence, reverse=True)
    return found


class OnnxDetector:
    def __init__(
        self,
        model_path: Path,
        input_size: int,
        person_class_index: int,
        providers: Sequence[str],
        min_confidence: float,
        min_height_fraction: float,
        mean: Sequence[float] = (0.485, 0.456, 0.406),
        std: Sequence[float] = (0.229, 0.224, 0.225),
    ) -> None:
        if not model_path.is_file():
            raise ModelFileError(f"model file not found: {model_path}")
        self._size = input_size
        self._person = person_class_index
        self._min_conf = min_confidence
        self._min_height = min_height_fraction
        self._mean = np.asarray(mean, dtype=np.float32).reshape(1, 1, 3)
        self._std = np.asarray(std, dtype=np.float32).reshape(1, 1, 3)
        if "CUDAExecutionProvider" in providers:
            ort.preload_dlls()  # loads the pip-installed CUDA and cuDNN libraries (needed on Windows)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        # TF32 is off: on this GPU it moved scores by up to 0.2 against the FP32 reference.
        provider_options = [
            {"use_tf32": "0"} if name == "CUDAExecutionProvider" else {} for name in providers
        ]
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=options,
            providers=list(providers),
            provider_options=provider_options,
        )
        self._input_name = self._session.get_inputs()[0].name
        self._provider = str(self._session.get_providers()[0])
        logger.info("detector %s running on %s", model_path.name, self._provider)
        if providers and self._provider != providers[0]:
            logger.warning("asked for %s but running on %s", providers[0], self._provider)

    @classmethod
    def from_manifest(
        cls,
        manifest_path: Path,
        size: Literal["nano", "small"],
        providers: Sequence[str] = _DEFAULT_PROVIDERS,
        min_confidence: float = _DEFAULT_MIN_CONFIDENCE,
        min_height_fraction: float = _DEFAULT_MIN_HEIGHT_FRACTION,
    ) -> Self:
        entry: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))["models"][size]
        path = manifest_path.parent / entry["file"]
        if not path.is_file():
            raise ModelFileError(f"model file not found: {path}")
        actual = file_sha256(path)
        if actual != entry["sha256"]:
            raise ModelFileError(f"{path.name} sha256 {actual} does not match manifest {entry['sha256']}")
        return cls(
            path,
            int(entry["input_height"]),
            int(entry["person_class_index"]),
            providers,
            min_confidence,
            min_height_fraction,
            entry["normalisation_mean"],
            entry["normalisation_std"],
        )

    @property
    def provider(self) -> str:
        return self._provider

    def _preprocess(self, image: NDArray[np.uint8]) -> NDArray[np.float32]:
        # Resize in float, like the PyTorch reference. Resizing uint8 first rounds pixels and shifts scores.
        # Scaling to 0-1 after it gives the same values and works on far fewer pixels.
        size = (self._size, self._size)
        scaled = cv2.resize(image.astype(np.float32), size, interpolation=cv2.INTER_LINEAR)
        normal = (scaled / np.float32(255) - self._mean) / self._std
        return np.ascontiguousarray(normal.transpose(2, 0, 1)[None], dtype=np.float32)

    def _run(self, image: NDArray[np.uint8]) -> tuple[NDArray[np.float32], NDArray[np.float32]]:
        if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
            raise ValueError("image must be H x W x 3 uint8 RGB")
        boxes, logits = self._session.run(["dets", "labels"], {self._input_name: self._preprocess(image)})
        return boxes[0], logits[0]

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]:
        boxes, logits = self._run(image)
        return postprocess(boxes, logits, self._person, self._min_conf, self._min_height)

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        """People, and vehicles and animals, from one run of the model."""
        boxes, logits = self._run(image)
        people = postprocess(boxes, logits, self._person, self._min_conf, self._min_height)
        # Vehicles and animals keep their own floor: the person settings lower only the person one (D59).
        confidence = max(self._min_conf, _DEFAULT_MIN_CONFIDENCE)
        height = max(self._min_height, _DEFAULT_MIN_HEIGHT_FRACTION)
        return people, postprocess_things(boxes, logits, confidence, height)

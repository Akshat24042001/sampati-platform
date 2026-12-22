"""Grounding DINO tiny (ONNX, Apache-2.0) as an open-vocabulary kit detector (D38).

Loaded once and shared by every camera. `detect` is safe to call from several threads: runs are
serialised by a lock, so the GPU holds one session and one run at a time.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped,unused-ignore]
from numpy.typing import NDArray

from vision.config import ROOT_DIR
from vision.detect.onnx_detector import ModelFileError, file_sha256
from vision.ppe.items import CPU_MIN_CHECK_SECONDS
from vision.ppe.prompt import ItemHit, Prompt, score_items

log = logging.getLogger(__name__)

MODEL_DIR = ROOT_DIR / "local" / "models" / "grounding-dino-tiny"
MODEL_FILE = MODEL_DIR / "onnx" / "model.onnx"
VOCAB_FILE = MODEL_DIR / "vocab.txt"
# onnx-community/grounding-dino-tiny-ONNX, revision in MODEL_DIR/REVISION (D38).
MODEL_SHA256 = "267c8b00d269dc2dda0d8592812d3027abd5fb59f1cabf8e3d56f8fdf07f68ec"
INPUT_SIZE = 800
MEAN = np.asarray((0.485, 0.456, 0.406), dtype=np.float32).reshape(1, 1, 3)
STD = np.asarray((0.229, 0.224, 0.225), dtype=np.float32).reshape(1, 1, 3)
CUDA = "CUDAExecutionProvider"
PROVIDERS = (CUDA, "CPUExecutionProvider")


class OpenVocab(Protocol):
    """Finds prompt items in one RGB image. Boxes are fractions of that image."""

    @property
    def on_cpu(self) -> bool: ...

    def detect(self, image: NDArray[np.uint8], prompt: Prompt, min_score: float) -> list[ItemHit]: ...


def preprocess(image: NDArray[np.uint8]) -> NDArray[np.float32]:
    """Stretch to 800 x 800 (bilinear, as the model's processor), scale to 0-1, ImageNet mean and std."""
    scaled = cv2.resize(image, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_LINEAR)
    normal = (scaled.astype(np.float32) / 255.0 - MEAN) / STD
    return np.ascontiguousarray(normal.transpose(2, 0, 1)[None], dtype=np.float32)


class OpenVocabDetector:
    def __init__(self, model_path: Path = MODEL_FILE, providers: Sequence[str] = PROVIDERS) -> None:
        if not model_path.is_file():
            raise ModelFileError(f"safety kit model not found: {model_path}")
        if CUDA in providers:
            ort.preload_dlls()  # loads the pip-installed CUDA and cuDNN libraries (needed on Windows)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        try:
            self._session = ort.InferenceSession(
                str(model_path), sess_options=options, providers=list(providers)
            )
        except Exception:
            log.exception("safety kit model could not start on %s, trying the CPU", providers[0])
            self._session = ort.InferenceSession(
                str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
            )
        self.provider = str(self._session.get_providers()[0])
        self._lock = threading.Lock()
        if self.on_cpu:
            log.warning(
                "safety kit model running on the CPU: at most one check per camera every %.0f s",
                CPU_MIN_CHECK_SECONDS,
            )
        else:
            log.info("safety kit model running on %s", self.provider)

    @classmethod
    def load_pinned(cls) -> OpenVocabDetector:
        """The pinned model file, refused if its sha256 does not match (D38)."""
        actual = file_sha256(MODEL_FILE) if MODEL_FILE.is_file() else "missing"
        if actual != MODEL_SHA256:
            raise ModelFileError(f"safety kit model sha256 {actual} does not match {MODEL_SHA256}")
        return cls()

    @property
    def on_cpu(self) -> bool:
        return self.provider != CUDA

    def detect(self, image: NDArray[np.uint8], prompt: Prompt, min_score: float) -> list[ItemHit]:
        if not prompt.spans:
            return []
        ids = np.asarray([prompt.ids], dtype=np.int64)
        feed = {
            "pixel_values": preprocess(image),
            "input_ids": ids,
            "token_type_ids": np.zeros_like(ids),
            "attention_mask": np.ones_like(ids),
            "pixel_mask": np.ones((1, INPUT_SIZE, INPUT_SIZE), dtype=np.int64),
        }
        with self._lock:
            logits, boxes = self._session.run(["logits", "pred_boxes"], feed)
        return score_items(logits[0], boxes[0], prompt, min_score)

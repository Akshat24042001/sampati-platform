"""What every camera's safety kit check shares: the model (loaded on first use), the items, the settings
and one worker thread, so the GPU runs one kit check at a time and the live loop never waits."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import numpy as np

from vision.ppe.detector import INPUT_SIZE, VOCAB_FILE, OpenVocab, OpenVocabDetector
from vision.ppe.items import CPU_MIN_CHECK_SECONDS, BodyArea, PpeItem, PpeSettings
from vision.ppe.prompt import Prompt, build_prompt
from vision.ppe.tokenizer import WordPiece

log = logging.getLogger(__name__)

Loader = Callable[[], tuple[OpenVocab, WordPiece]]


WARM_UP_WORDS = "helmet."


def load_pinned() -> tuple[OpenVocab, WordPiece]:
    """The pinned model and its vocabulary, with one blank run so the first real one is not slow."""
    started = time.monotonic()
    detector, tokenizer = OpenVocabDetector.load_pinned(), WordPiece.from_file(VOCAB_FILE)
    warm = build_prompt([PpeItem("warm", "warm", WARM_UP_WORDS, BodyArea.ANY)], tokenizer)
    detector.detect(np.zeros((INPUT_SIZE, INPUT_SIZE, 3), dtype=np.uint8), warm, 1.0)
    log.info("safety kit model ready in %.1f s", time.monotonic() - started)
    return detector, tokenizer


class PpeHub:
    def __init__(self, loader: Loader = load_pinned) -> None:
        self.items: tuple[PpeItem, ...] = ()
        self.settings = PpeSettings()
        self._loader = loader
        self._model: tuple[OpenVocab, WordPiece] | None = None
        self._failed = False
        self._load_lock = threading.Lock()
        self._prompts: dict[tuple[PpeItem, ...], Prompt] = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ppe")

    def update(self, items: Sequence[PpeItem], settings: PpeSettings) -> None:
        self.items = tuple(items)
        self.settings = settings

    @property
    def enabled_items(self) -> tuple[PpeItem, ...]:
        return tuple(i for i in self.items if i.enabled)

    def model(self) -> tuple[OpenVocab, WordPiece] | None:
        """The model, loaded on first use. A failed load is logged once and not tried again."""
        with self._load_lock:
            if self._model is None and not self._failed:
                try:
                    self._model = self._loader()
                except Exception:
                    self._failed = True
                    log.exception("safety kit model not loaded; kit checks stay Unknown")
            return self._model

    def prompt(self, items: tuple[PpeItem, ...], tokenizer: WordPiece) -> Prompt:
        if items not in self._prompts:
            self._prompts[items] = build_prompt(items, tokenizer)
        return self._prompts[items]

    def interval(self) -> float:
        """Seconds between checks of one camera; never under 15 s while the model runs on the CPU."""
        model = self._model
        if model is not None and model[0].on_cpu:
            return max(self.settings.check_seconds, CPU_MIN_CHECK_SECONDS)
        return self.settings.check_seconds

    def submit(self, fn: Callable[..., Any], *args: Any) -> Future[Any]:
        return self._executor.submit(fn, *args)

    def wait_idle(self) -> None:
        """Block until every job handed in so far has finished (one worker, so jobs run in order)."""
        self._executor.submit(lambda: None).result()

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

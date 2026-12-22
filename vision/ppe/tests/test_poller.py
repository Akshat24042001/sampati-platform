"""The vision poll picks up a waiting "Test now" request and writes its result (D38), with fakes."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from vision.ppe import poller
from vision.ppe.hub import PpeHub
from vision.ppe.items import PpeItem, PpeSettings
from vision.ppe.reader import TestRequest
from vision.ppe.tests.test_checker import HELMET, FakeModel
from vision.ppe.tests.test_tokenizer import SMALL
from vision.ppe.tests.test_trial import FakePeople
from vision.ppe.tokenizer import WordPiece

CAMERA = uuid.uuid4()


class FakeReader:
    def __init__(self, requests: list[TestRequest]) -> None:
        self.waiting = requests
        self.finished: dict[uuid.UUID, tuple[bool, str | None, dict[str, Any] | None]] = {}
        self.done = asyncio.Event()

    async def load(self, site_id: uuid.UUID) -> tuple[list[PpeItem], PpeSettings]:
        return [HELMET], PpeSettings()

    async def pending_tests(self, site_id: uuid.UUID) -> list[TestRequest]:
        waiting, self.waiting = self.waiting, []
        return waiting

    async def finish_test(
        self, test_id: uuid.UUID, ok: bool, message: str | None, result: dict[str, Any] | None
    ) -> None:
        self.finished[test_id] = (ok, message, result)
        self.done.set()


def _request(age_seconds: float = 1.0, camera: uuid.UUID = CAMERA) -> TestRequest:
    return TestRequest(uuid.uuid4(), camera, ("h",), datetime.now(UTC) - timedelta(seconds=age_seconds))


async def _poll(reader: FakeReader, hub: PpeHub) -> None:
    def people(camera_id: uuid.UUID) -> FakePeople | None:
        return FakePeople() if camera_id == CAMERA else None

    task = asyncio.create_task(
        poller.poll_ppe(reader, hub, uuid.uuid4(), lambda: 0.01, people, "127.0.0.1")  # type: ignore[arg-type]
    )
    try:
        await asyncio.wait_for(reader.done.wait(), timeout=10)
        await asyncio.sleep(0.05)
    finally:
        task.cancel()


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PpeHub:
    monkeypatch.setenv("SAMPATI_PPE_TEST_DIR", str(tmp_path))
    monkeypatch.setattr(poller, "grab_frame", lambda host, cam: np.full((120, 160, 3), 90, dtype=np.uint8))
    model = FakeModel()
    model.helmet = True
    return PpeHub(loader=lambda: (model, WordPiece(SMALL)))


def test_a_waiting_request_is_answered_with_a_picture(hub: PpeHub, tmp_path: Path) -> None:
    request = _request()
    reader = FakeReader([request])
    asyncio.run(_poll(reader, hub))
    ok, message, result = reader.finished[request.test_id]
    assert ok and message is None
    assert result == {"people": [{"number": 1, "items": {"h": True}}]}
    assert (tmp_path / f"{request.test_id}.jpg").is_file()


def test_old_or_unknown_camera_requests_fail_with_a_plain_message(hub: PpeHub) -> None:
    old, lost = _request(age_seconds=600), _request(camera=uuid.uuid4())
    reader = FakeReader([old, lost])

    async def both() -> None:
        await _poll(reader, hub)
        while len(reader.finished) < 2:
            await asyncio.sleep(0.01)

    asyncio.run(both())
    assert reader.finished[old.test_id] == (False, poller.TOO_OLD, None)
    assert reader.finished[lost.test_id] == (False, poller.NO_CAMERA, None)

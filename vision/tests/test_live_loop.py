"""Live cameras (P3-03): restream address, reconnect waits, health settings, and the stall guarantee."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from contracts.vision import Box, Detection, Point, ZoneDef
from vision.camera_runner import CameraRunner
from vision.clock import FakeClock
from vision.config import DEFAULT_GO2RTC_HOST, DEFAULT_GO2RTC_RTSP_PORT, load_config
from vision.detect.fake import FakeDetector
from vision.health.checker import HealthConfig
from vision.live_loop import Backoff, SourceFactory, go2rtc_url, run_live
from vision.setup_reader import (
    DEFAULT_MAX_WAIT_SECONDS,
    CameraSetup,
    SettingRow,
    build_setup,
    health_config,
)
from vision.sources.base import SourceError
from vision.store import Store
from vision.tests.live_scenario import UNKNOWN_DEADLINE_SECONDS, stall_and_recover

T0 = datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
SQUARE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))


class RecordingStore:
    """Stands in for `Store`: keeps the periods and incidents vision would write."""

    def __init__(self) -> None:
        self.zone_periods: list[tuple[datetime, str]] = []
        self.health_periods: list[tuple[datetime, bool, str | None]] = []
        self.incidents: list[dict[str, Any]] = []
        self.watermarks: list[datetime] = []

    async def open_incidents(self) -> set[tuple[str, str]]:
        return set()

    async def zone_sample(self, *args: Any) -> None:
        return None

    async def zone_state(self, zone_key: uuid.UUID, ts: datetime, state: str) -> bool:
        if self.zone_periods and self.zone_periods[-1][1] == state:
            return False
        self.zone_periods.append((ts, state))
        return True

    async def camera_health(
        self, camera_id: uuid.UUID, ts: datetime, healthy: bool, reason: str | None
    ) -> bool:
        if self.health_periods and self.health_periods[-1][1:] == (healthy, reason):
            return False
        self.health_periods.append((ts, healthy, reason))
        return True

    async def create_incident(self, row: dict[str, Any], snapshot: str | None = None) -> uuid.UUID | None:
        self.incidents.append(row)
        return uuid.uuid4()

    async def add_repeat(self, *args: Any) -> None:
        return None

    async def resolve_open(self, *args: Any) -> None:
        return None

    async def watermark(self, camera_id: uuid.UUID, ts: datetime) -> None:
        self.watermarks.append(ts)

    async def foot_points(self, *args: Any) -> None:
        return None


def _camera() -> CameraSetup:
    return CameraSetup(
        camera_id=uuid.uuid4(), name="Cam", source_kind="rtsp", file_path=None, created_at=T0,
        checks_per_second=2.0, model="nano", head_blur=True,
    )  # fmt: skip


def test_rtsp_url_has_no_login() -> None:
    cam_id = str(uuid.uuid4())
    url = go2rtc_url(DEFAULT_GO2RTC_HOST, DEFAULT_GO2RTC_RTSP_PORT, cam_id)
    assert url == f"rtsp://127.0.0.1:8554/{cam_id}"
    assert "@" not in url
    config = load_config(
        {"SAMPATI_VISION_GO2RTC_HOST": "127.0.0.2", "SAMPATI_VISION_GO2RTC_RTSP_PORT": "9"}, Path("none")
    )
    assert (config.go2rtc_host, config.go2rtc_rtsp_port) == ("127.0.0.2", 9)


def test_reconnect_waits_grow_and_stop_at_the_longest() -> None:
    backoff = Backoff(2, DEFAULT_MAX_WAIT_SECONDS)
    waits = [backoff.next() for _ in range(8)]
    assert waits == [2, 4, 8, 16, 32, 60, 60, 60]
    backoff.reset()
    assert backoff.next() == 2


def test_health_settings_follow_the_registry_with_camera_overrides() -> None:
    cam = uuid.uuid4()
    other = uuid.uuid4()
    rows = [
        SettingRow("health.dark_seconds", "site", None, 20),
        SettingRow("health.dark_seconds", "camera", cam, 40),
        SettingRow("health.blur_ratio", "camera", other, 0.2),
        SettingRow("camera.read_timeout_seconds", "camera", cam, 6),
    ]
    assert health_config([], cam) == HealthConfig()
    assert health_config(rows, cam).dark_seconds == 40
    assert health_config(rows, other).dark_seconds == 20 and health_config(rows, other).blur_ratio == 0.2
    row = SimpleNamespace(id=cam, name="C", source_kind="rtsp", file_path=None, created_at=T0)
    setup = build_setup(uuid.uuid4(), 1, [row], [], [], rows, [])
    assert setup.cameras[0].health.dark_seconds == 40 and setup.cameras[0].read_timeout_seconds == 6
    assert setup.cameras[0].reconnect_first_wait_seconds == 2


def test_stalled_camera_goes_unknown_within_15_seconds_and_comes_back() -> None:
    cam = _camera()
    zone = ZoneDef(
        zone_id=str(uuid.uuid4()), name="Z", polygon=SQUARE, camera_ids=(str(cam.camera_id),), min_people=1
    )
    store = RecordingStore()
    person = Detection(box=Box(x1=0.4, y1=0.3, x2=0.6, y2=0.9), confidence=0.9)
    runner = CameraRunner(
        cam,
        uuid.uuid4(),
        [zone],
        {zone.zone_id: 3.0},
        [],
        cast(Store, store),
        Path("."),
        FakeDetector([[person]]),
    )
    clock = FakeClock(T0)
    seen: list[list[tuple[datetime, str]]] = []

    async def at_deadline(last_frame: datetime) -> None:
        seen.append(list(store.zone_periods))
        assert store.zone_periods[-1][1] == "unknown"
        assert store.zone_periods[-1][0] <= last_frame + timedelta(seconds=UNKNOWN_DEADLINE_SECONDS)

    asyncio.run(stall_and_recover(runner, clock, at_deadline))
    assert seen, "the 15 second check never ran"
    states = [s for _, s in store.zone_periods]
    # No Empty at all: after a start or reconnect the zone stays Unknown until smoothing is covered.
    assert states == ["unknown", "covered", "unknown", "covered"]
    stall = states.index("unknown", 1)
    assert states[stall - 1] == "covered"
    assert store.incidents == []
    assert [(h, r) for _, h, r in store.health_periods] == [
        (False, "no_frames"), (True, None), (False, "no_frames"), (True, None),
    ]  # fmt: skip
    assert store.watermarks and max(store.watermarks) <= (runner.last_ts or T0)


class _Refusing:
    """A source that never connects."""

    def open(self) -> None:
        raise SourceError("cannot open")

    def read(self) -> None:
        return None

    def close(self) -> None:
        return None


def test_a_camera_that_never_connects_waits_longer_each_time_and_stays_unknown() -> None:
    cam = _camera()
    zone = ZoneDef(
        zone_id=str(uuid.uuid4()), name="Z", polygon=SQUARE, camera_ids=(str(cam.camera_id),), min_people=1
    )
    store = RecordingStore()
    runner = CameraRunner(
        cam,
        uuid.uuid4(),
        [zone],
        {zone.zone_id: 3.0},
        [],
        cast(Store, store),
        Path("."),
        FakeDetector([[]]),
    )
    clock = FakeClock(T0)
    waits: list[float] = []
    stop = asyncio.Event()

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        clock.advance(seconds)
        if len(waits) == 8:
            stop.set()

    asyncio.run(
        run_live(runner, cast(SourceFactory, _Refusing), clock, tick_seconds=1000, sleep=sleep, stop=stop)
    )
    assert waits == [2, 4, 8, 16, 32, 60, 60, 60]
    assert [s for _, s in store.zone_periods] == ["unknown"]
    assert [(h, r) for _, h, r in store.health_periods] == [(False, "no_frames")]
    assert store.incidents == [] and store.watermarks == []

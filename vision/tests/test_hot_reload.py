"""A newly published version is loaded without a restart; a broken one keeps the old (blueprint 4.4)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef
from vision.camera_runner import CameraRunner
from vision.detect.fake import FakeDetector
from vision.service import poll_versions
from vision.setup_reader import CameraSetup, Setup, SetupReader
from vision.store import Store
from vision.tests.test_live_loop import RecordingStore
from vision.zones.counter import ZoneCounter
from vision.zones.limits import apply_rule_limits

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
SQUARE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
HALF = (Point(x=0, y=0), Point(x=0.5, y=0), Point(x=0.5, y=1), Point(x=0, y=1))
FAST = 0.01
CAM = CameraSetup(
    camera_id=uuid.uuid4(), name="Cam", source_kind="rtsp", file_path=None, created_at=T0,
    checks_per_second=2.0, model="nano", head_blur=True,
)  # fmt: skip


def _zone(name: str, polygon: tuple[Point, ...] = SQUARE, max_people: int | None = None) -> ZoneDef:
    return ZoneDef(
        zone_id=str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), name=name, polygon=polygon,
        camera_ids=(str(CAM.camera_id),), min_people=0, max_people=max_people,
    )  # fmt: skip


def _rule(
    zone: ZoneDef, compare: Compare, value: float, version: int, measure: str = "people_in_zone"
) -> RuleDef:
    return RuleDef(
        rule_id=str(uuid.uuid4()), version=version, name="r", measure=measure, zone_ids=(zone.zone_id,),
        compare=compare, value=value, for_seconds=0, severity=Severity.HIGH, cooldown_seconds=0,
    )  # fmt: skip


def _setup(number: int, zones: list[ZoneDef], rules: list[RuleDef]) -> Setup:
    smoothing = {z.zone_id: 3.0 for z in zones}
    return Setup(uuid.uuid4(), number, [CAM], apply_rule_limits(zones, rules), smoothing, rules, FAST)


class FakeReader:
    """Publishes the given versions one after another; `None` in place of a setup means loading fails."""

    def __init__(self, versions: list[tuple[int, Setup | None]]) -> None:
        self.versions = versions
        self.index = 0
        self.stamp: tuple[int, str] = (0, "")
        self.permits: frozenset[str] = frozenset()

    async def latest_number(self, site_id: uuid.UUID) -> int | None:
        return self.versions[self.index][0]

    async def settings_stamp(self, site_id: uuid.UUID) -> tuple[int, str]:
        return self.stamp

    async def open_permit_zones(self, site_id: uuid.UUID, now: datetime) -> frozenset[str]:
        return self.permits

    async def load(self, site_id: uuid.UUID) -> Setup | None:
        setup = self.versions[self.index][1]
        if setup is None:
            raise RuntimeError("broken version")
        return setup


def test_rules_set_the_zone_colour_limits() -> None:
    store, post = _zone("Store"), _zone("Post")
    rules = [_rule(store, Compare.GT, 0, 1), _rule(post, Compare.LT, 1, 1)]
    got = {z.name: (z.min_people, z.max_people) for z in apply_rule_limits([store, post], rules)}
    assert got == {"Store": (0, 0), "Post": (1, None)}
    capped = _zone("Capped", max_people=5)
    assert apply_rule_limits([capped], [_rule(capped, Compare.GTE, 3, 1)])[0].max_people == 2
    clash = [_rule(store, Compare.GT, 0, 1), _rule(store, Compare.LT, 2, 1)]
    assert apply_rule_limits([store], clash)[0] == store


def test_counter_keeps_its_counts_when_only_limits_change() -> None:
    zone = _zone("Bay")
    counter = ZoneCounter(zone, 3.0)
    assert counter.retarget(zone.model_copy(update={"max_people": 0}), 3.0)
    assert counter.zone.max_people == 0
    assert not counter.retarget(_zone("Bay", HALF), 3.0)


def test_new_version_is_loaded_without_restart_and_a_broken_one_keeps_the_old() -> None:
    bay = _zone("Bay")
    first = _setup(1, [bay], [_rule(bay, Compare.LT, 1, 1)])
    store_zone = _zone("Store", HALF)
    second = _setup(2, [bay, store_zone], [_rule(store_zone, Compare.GT, 0, 2)])
    bad_rule = _setup(4, [bay], [_rule(bay, Compare.LT, 1, 4, measure="helmet_missing")])
    runner = CameraRunner(
        CAM, first.site_id, first.zones, first.zone_smoothing, first.rules,
        cast(Store, RecordingStore()), Path("."), FakeDetector([[]]),
    )  # fmt: skip
    reader = FakeReader([(2, second), (3, None), (4, bad_rule)])

    async def scenario() -> None:
        task = asyncio.create_task(poll_versions(cast(SetupReader, reader), first.site_id, [runner], first))
        try:
            await asyncio.sleep(FAST * 10)
            names = {z.name: z.max_people for z in runner.zones}
            assert names == {"Bay": None, "Store": 0}
            assert [r.version for r in runner.rules] == [2]
            for step in (1, 2):
                reader.index = step
                await asyncio.sleep(FAST * 10)
                assert {z.name for z in runner.zones} == {"Bay", "Store"}
                assert [r.version for r in runner.rules] == [2]
        finally:
            task.cancel()

    asyncio.run(scenario())


class CameraReader(FakeReader):
    """A reader whose set of enabled cameras can change while the version number stays the same."""

    def __init__(self, setup: Setup) -> None:
        super().__init__([(1, setup)])
        self.enabled = frozenset(c.camera_id for c in setup.cameras)

    async def enabled_camera_ids(self, site_id: uuid.UUID) -> frozenset[uuid.UUID]:
        return self.enabled


def test_a_camera_switched_on_or_off_starts_and_stops_without_a_restart() -> None:
    from dataclasses import replace

    from vision.service import Fleet

    bay = _zone("Bay")
    first = _setup(1, [bay], [])
    other = replace(CAM, camera_id=uuid.uuid4(), name="Gate")
    both = replace(first, cameras=[CAM, other])
    started: list[str] = []
    stopped: list[str] = []

    async def play(runner: CameraRunner) -> None:
        started.append(runner.camera.name)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.append(runner.camera.name)
            raise

    def make(setup: Setup) -> list[CameraRunner]:
        return [
            CameraRunner(
                c, setup.site_id, [], {}, [], cast(Store, RecordingStore()), Path("."), FakeDetector([[]])
            )
            for c in setup.cameras
        ]

    runners = make(replace(first, cameras=[CAM]))
    fleet = Fleet(runners, make, play)
    reader = CameraReader(both)
    loaded: list[int] = []

    async def on_loaded(n: int) -> None:
        loaded.append(n)

    async def scenario() -> None:
        fleet.start(runners[0])
        reader.enabled = frozenset({CAM.camera_id, other.camera_id})
        task = asyncio.create_task(
            poll_versions(cast(SetupReader, reader), first.site_id, runners, first, fleet, on_loaded)
        )
        try:
            await asyncio.sleep(FAST * 10)
            assert sorted(started) == ["Cam", "Gate"] and len(runners) == 2 and loaded == [1]
            reader.versions = [(1, replace(first, cameras=[other]))]
            reader.enabled = frozenset({other.camera_id})
            await asyncio.sleep(FAST * 10)
            assert stopped == ["Cam"] and [r.camera.name for r in runners] == ["Gate"]
        finally:
            task.cancel()
            fleet.stop()

    asyncio.run(scenario())


def test_a_changed_setting_reaches_the_camera_without_a_new_version() -> None:
    from dataclasses import replace

    from vision.measures.still_watch import StillConfig

    bay = _zone("Bay")
    first = _setup(1, [bay], [_rule(bay, Compare.LT, 1, 1)])
    runner = CameraRunner(
        CAM, first.site_id, first.zones, first.zone_smoothing, first.rules,
        cast(Store, RecordingStore()), Path("."), FakeDetector([[]]),
    )  # fmt: skip
    calmer = StillConfig(window_seconds=9.0, move_limit=0.02, keep_lost_seconds=3.0)
    same_number = replace(first, cameras=[replace(CAM, still=calmer)])
    reader = FakeReader([(1, same_number)])

    async def scenario() -> None:
        task = asyncio.create_task(poll_versions(cast(SetupReader, reader), first.site_id, [runner], first))
        try:
            await asyncio.sleep(FAST * 10)
            assert runner.camera.still == CAM.still  # nothing changed yet
            reader.stamp = (1, "later")
            await asyncio.sleep(FAST * 10)
            assert runner.camera.still == calmer
        finally:
            task.cancel()

    asyncio.run(scenario())


def test_an_opened_permit_reaches_the_camera_on_the_next_poll() -> None:
    bay = _zone("Bay")
    rule = _rule(bay, Compare.GTE, 1, 1).model_copy(update={"permit": "without"})
    first = _setup(1, [bay], [rule])
    runner = CameraRunner(
        CAM, first.site_id, first.zones, first.zone_smoothing, first.rules,
        cast(Store, RecordingStore()), Path("."), FakeDetector([[]]),
    )  # fmt: skip
    reader = FakeReader([(1, first)])

    async def scenario() -> None:
        task = asyncio.create_task(poll_versions(cast(SetupReader, reader), first.site_id, [runner], first))
        try:
            await asyncio.sleep(FAST * 10)
            assert runner._engine.is_on(rule, bay.zone_id, T0)
            reader.permits = frozenset({bay.zone_id})
            await asyncio.sleep(FAST * 10)
            assert not runner._engine.is_on(rule, bay.zone_id, T0)
        finally:
            task.cancel()

    asyncio.run(scenario())

"""Vision service against a throwaway migrated database (P2-08).

FakeSource and FakeDetector drive the real runner, store and setup reader. The database is made
with the owner login, migrated with an Alembic subprocess, and dropped at the end. Nothing here
imports `backend`.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import MetaData, insert, select, text, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from contracts.db import tables as t
from contracts.vision import Box, Detection
from vision.camera_runner import CameraRunner
from vision.config import DEV_ENV_FILE, ROOT_DIR, load_config, read_env_file
from vision.detect.fake import FakeDetector
from vision.setup_reader import Setup, SetupReader
from vision.sources.fake import FakeSource, make_frame
from vision.store import Store

START_COMMAND = (
    ".venv/Scripts/python tools/dev_env.py && "
    "docker compose -f infra/compose.dev.yml --env-file local/dev.env up -d"
)
SECONDS_EMPTY = 60
PICTURES = 5  # one alert picture and a strip of four (A-11)
SECONDS_PERSON = 10
RULE_SECONDS = 30
CHECKS = 2


@dataclass
class Env:
    database: str
    site: uuid.UUID
    camera: uuid.UUID
    zone: uuid.UUID
    rule: uuid.UUID
    media: Path


def _url(user: str, password: str, database: str) -> URL:
    cfg = load_config()
    return URL.create(
        "postgresql+asyncpg",
        username=user,
        password=password,
        host=cfg.db_host,
        port=cfg.db_port,
        database=database,
    )


def _owner_url(database: str) -> URL:
    env = {**read_env_file(DEV_ENV_FILE), **os.environ}
    return _url(env.get("SAMPATI_OWNER_USER", "sampati_owner"), env["SAMPATI_OWNER_PASSWORD"], database)


async def _admin(sql: str) -> None:
    engine = create_async_engine(
        _owner_url("postgres"), isolation_level="AUTOCOMMIT", connect_args={"timeout": 5}
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text(sql))
    finally:
        await engine.dispose()


async def _seed(database: str, media: Path) -> Env:
    """One site, one file camera, one full-view zone, one rule, published as version 1."""
    env = Env(database, uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), media)
    engine = create_async_engine(_owner_url(database))
    md = MetaData()
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda c: md.reflect(
                c, only=["sites", "cameras", "config_versions", "zones", "zone_cameras", "rules"]
            )
        )
        version, zone_row = uuid.uuid4(), uuid.uuid4()
        T = md.tables
        await conn.execute(insert(T["sites"]).values(id=env.site, name="Test site"))
        await conn.execute(
            insert(T["cameras"]).values(
                id=env.camera,
                site_id=env.site,
                name="Cam",
                source_kind="file",
                file_path="x.mp4",
                enabled=True,
            )
        )
        await conn.execute(
            insert(T["config_versions"]).values(
                id=version, site_id=env.site, number=1, status="draft", created_by="test"
            )
        )
        square = [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}, {"x": 0, "y": 1}]
        await conn.execute(
            insert(T["zones"]).values(
                id=zone_row,
                site_id=env.site,
                config_version_id=version,
                zone_key=env.zone,
                name="Whole view",
                polygon=square,
                min_people=1,
            )
        )
        await conn.execute(insert(T["zone_cameras"]).values(zone_id=zone_row, camera_id=env.camera))
        body = {
            "rule_id": str(env.rule), "version": 1, "name": "Nobody in the room", "measure": "people_in_zone",
            "zone_ids": [str(env.zone)], "camera_ids": [], "compare": "lt", "value": 1,
            "for_seconds": RULE_SECONDS, "schedule": "always", "severity": "medium",
            "cooldown_seconds": 600, "actions": [],
        }  # fmt: skip
        await conn.execute(
            insert(T["rules"]).values(
                id=uuid.uuid4(),
                site_id=env.site,
                config_version_id=version,
                rule_key=env.rule,
                name="Nobody in the room",
                body=body,
            )
        )
        await conn.execute(
            update(T["config_versions"])
            .where(T["config_versions"].c.id == version)
            .values(status="published")
        )
    await engine.dispose()
    return env


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Env]:
    name = f"sampati_test_{uuid.uuid4().hex[:12]}"
    try:
        asyncio.run(_admin(f'CREATE DATABASE "{name}"'))
    except (OSError, SQLAlchemyError, TimeoutError) as exc:
        pytest.fail(f"Dev database is not reachable ({type(exc).__name__}). Start it with: {START_COMMAND}")
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
            cwd=ROOT_DIR,
            env={**os.environ, "SAMPATI_DB_NAME": name},
            check=True,
            capture_output=True,
        )
        yield asyncio.run(_seed(name, tmp_path_factory.mktemp("media")))
    finally:
        asyncio.run(_admin(f'DROP DATABASE "{name}" WITH (FORCE)'))


def _vision_engine(env: Env) -> AsyncEngine:
    cfg = load_config()
    return create_async_engine(_url(cfg.db_user, cfg.db_password, env.database))


def _person() -> Detection:
    return Detection(box=Box(x1=0.4, y1=0.3, x2=0.6, y2=0.9), confidence=0.9)


def _frames(camera: str, start: datetime, seconds: int, first_index: int = 0) -> list[Any]:
    """Two frames a second; the picture changes each frame so the camera never looks frozen."""
    return [
        make_frame(camera, first_index + i, start + timedelta(seconds=i / CHECKS), value=100 + (i % 2) * 40)
        for i in range(seconds * CHECKS)
    ]


async def _run(env: Env, empty: bool, seconds: int, offset: int = 0) -> Setup:
    """Run the camera for `seconds`: an empty room, or one person. `offset` shifts the clip start."""
    engine = _vision_engine(env)
    try:
        reader = SetupReader(engine)
        await reader.connect()
        setup = await reader.load(env.site)
        assert setup is not None
        cam = setup.cameras[0]
        runner = CameraRunner(
            cam, env.site, setup.zones, setup.zone_smoothing, setup.rules, Store(engine, env.site),
            env.media, FakeDetector([[] if empty else [_person()]]),
        )  # fmt: skip
        start = cam.created_at + timedelta(seconds=offset)
        await runner.run(FakeSource(_frames(str(cam.camera_id), start, seconds)))
        return setup
    finally:
        await engine.dispose()


async def _rows(env: Env, table: Any, *where: Any) -> list[Any]:
    engine = create_async_engine(_owner_url(env.database))
    try:
        async with engine.connect() as conn:
            return list((await conn.execute(select(table).where(*where))).all())
    finally:
        await engine.dispose()


def test_setup_reader_loads_the_published_version(env: Env) -> None:
    async def go() -> Setup:
        engine = _vision_engine(env)
        try:
            reader = SetupReader(engine)
            await reader.connect()
            assert await reader.first_site_id() == env.site
            setup = await reader.load(env.site)
            assert setup is not None
            return setup
        finally:
            await engine.dispose()

    setup = asyncio.run(go())
    assert setup.version_number == 1 and [str(c.camera_id) for c in setup.cameras] == [str(env.camera)]
    assert setup.cameras[0].checks_per_second == 2.0 and setup.zone_smoothing == {str(env.zone): 3.0}
    assert setup.zones[0].camera_ids == (str(env.camera),) and setup.rules[0].rule_id == str(env.rule)


def test_empty_zone_makes_exactly_one_incident_and_a_second_run_makes_none(env: Env) -> None:
    asyncio.run(_run(env, empty=True, seconds=SECONDS_EMPTY))
    first = asyncio.run(_rows(env, t.incidents))
    assert len(first) == 1
    inc = first[0]
    assert inc.status == "open" and inc.rule_version == 1 and inc.severity == "medium"
    assert inc.subject_id == env.zone and inc.rule_key == env.rule and inc.model_name == "nano"
    assert inc.idempotency_key.startswith(f"{env.rule}:1:{env.zone}:")
    ex = inc.explanation
    for name in (
        "rule_id", "rule_version", "subject_id", "measure", "value", "compare", "threshold",
        "condition_since", "fired_at", "severity", "model_name", "smoothing_seconds",
        "checks_per_second", "zone_count", "camera_health", "told",
    ):  # fmt: skip
        assert name in ex, name
    assert ex["zone_count"] == {"count": 0, "state": "empty", "partly_seen": False}
    assert ex["smoothing_seconds"] == 3.0 and ex["checks_per_second"] == 2.0
    saved = asyncio.run(_rows(env, t.incident_media))
    media = [m for m in saved if m.kind == "snapshot"]
    strip = sorted((m for m in saved if m.kind == "strip"), key=lambda m: m.position)
    assert len(media) == 1 and [m.position for m in strip] == [0, 1, 2, 3]  # alert picture and strip (A-11)
    assert len(saved) == PICTURES and all((env.media / m.path).is_file() for m in saved)
    assert {m.incident_id for m in saved} == {inc.id}
    (created_audit,) = asyncio.run(_rows(env, t.audit_log, t.audit_log.c.action == "incident.create"))
    assert created_audit.new_value["snapshot"] == media[0].path  # same transaction as the incident
    assert asyncio.run(_rows(env, t.vision_watermarks))
    samples = asyncio.run(_rows(env, t.zone_samples))
    assert 5 <= len(samples) <= SECONDS_EMPTY // 10 + 1
    # The camera needs a few seconds to be trusted: Unknown at first, with no number, never 0.
    assert (samples[0].state, samples[0].count) == ("unknown", None)
    assert all((x.state, x.count) == ("empty", 0) for x in samples[1:])
    periods = asyncio.run(_rows(env, t.zone_state_periods))
    assert [(p.state, p.ended_at is None) for p in sorted(periods, key=lambda p: p.started_at)] == [
        ("unknown", False),
        ("empty", True),
    ]
    health = asyncio.run(_rows(env, t.camera_health_periods))
    assert [(h.healthy, h.reason) for h in sorted(health, key=lambda h: h.started_at)] == [
        (False, "no_frames"),
        (True, None),
    ]

    asyncio.run(_run(env, empty=True, seconds=SECONDS_EMPTY))  # same input again
    assert len(asyncio.run(_rows(env, t.incidents))) == 1
    assert len(asyncio.run(_rows(env, t.incident_media))) == PICTURES
    assert len(list(env.media.rglob("*.jpg"))) == PICTURES  # the duplicate's pictures were removed


def test_recovered_zone_resolves_the_incident_with_an_audit_row(env: Env) -> None:
    asyncio.run(_run(env, empty=False, seconds=SECONDS_PERSON, offset=SECONDS_EMPTY + 1))
    (inc,) = asyncio.run(_rows(env, t.incidents))
    assert inc.status == "resolved" and inc.resolved_reason == "auto" and inc.resolved_by == "system:vision"
    assert inc.resolved_at is not None
    audit = asyncio.run(_rows(env, t.audit_log, t.audit_log.c.action == "incident.auto_resolve"))
    assert len(audit) == 1 and audit[0].actor_label == "system:vision" and audit[0].entity_id == str(inc.id)
    created = asyncio.run(_rows(env, t.audit_log, t.audit_log.c.action == "incident.create"))
    assert len(created) == 1
    periods = asyncio.run(_rows(env, t.zone_state_periods))
    assert {p.state for p in periods} >= {"unknown", "empty", "covered"} and sum(
        p.ended_at is None for p in periods
    ) == 1


def test_setup_reader_skips_a_removed_camera(env: Env) -> None:
    """A removed camera (deleted_at set, D50) is never read by vision, even if still marked enabled."""

    async def go() -> list[uuid.UUID]:
        owner = create_async_engine(_owner_url(env.database))
        md = MetaData()
        removed = uuid.uuid4()
        try:
            async with owner.begin() as conn:
                await conn.run_sync(lambda c: md.reflect(c, only=["cameras"]))
                cams = md.tables["cameras"]
                await conn.execute(
                    insert(cams).values(
                        id=removed,
                        site_id=env.site,
                        name=f"Gone {removed.hex[:6]}",
                        source_kind="file",
                        file_path="x.mp4",
                        enabled=True,
                        deleted_at=datetime.now().astimezone(),
                    )
                )
        finally:
            await owner.dispose()
        engine = _vision_engine(env)
        try:
            reader = SetupReader(engine)
            await reader.connect()
            ids = list(await reader.enabled_camera_ids(env.site))
        finally:
            await engine.dispose()
        assert env.camera in ids
        return [removed] if removed in ids else []

    assert asyncio.run(go()) == []


def test_vision_reads_open_permits_and_the_site_time_zone(env: Env) -> None:
    """The vision role may read permits (migration 0015); closed and expired ones are left out (D43)."""

    async def go() -> tuple[frozenset[str], str]:
        owner = create_async_engine(_owner_url(env.database))
        md = MetaData()
        now = datetime.now().astimezone()
        zones = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
        try:
            async with owner.begin() as conn:
                await conn.run_sync(lambda c: md.reflect(c, only=["permits"]))
                rows: list[dict[str, Any]] = [
                    {"valid_until": now + timedelta(hours=1), "closed_at": None},
                    {"valid_until": now - timedelta(minutes=1), "closed_at": None},
                    {"valid_until": now + timedelta(hours=1), "closed_at": now},
                ]
                for zone, row in zip(zones, rows, strict=True):
                    values: dict[str, Any] = {
                        "id": uuid.uuid4(),
                        "site_id": env.site,
                        "zone_key": zone,
                        "work": "w",
                    }
                    await conn.execute(insert(md.tables["permits"]).values(issued_by="t", **values, **row))
        finally:
            await owner.dispose()
        engine = _vision_engine(env)
        try:
            reader = SetupReader(engine)
            await reader.connect()
            found = await reader.open_permit_zones(env.site, now)
            # A moment in the past counts what was open then (D53): nothing before, the same one just after.
            later = datetime.now().astimezone() + timedelta(seconds=10)
            assert await reader.permit_zones_at(env.site, now - timedelta(hours=1)) == frozenset()
            assert await reader.permit_zones_at(env.site, later) == found
            setup = await reader.load(env.site)
            assert setup is not None
            return found, setup.timezone
        finally:
            await engine.dispose()

    found, zone = asyncio.run(go())
    assert len(found) == 1
    assert zone == "Asia/Kolkata"


def test_a_repeat_counts_on_the_newest_incident_with_an_audit_row(env: Env) -> None:
    """D45: a repeat adds 1 to the newest incident of the rule and zone, no new incident."""

    async def go() -> tuple[uuid.UUID | None, uuid.UUID | None]:
        engine = _vision_engine(env)
        try:
            store = Store(engine, env.site)
            at = datetime.now().astimezone()
            first = await store.add_repeat(str(env.rule), str(env.zone), at)
            missing = await store.add_repeat(str(env.rule), str(uuid.uuid4()), at)
            return first, missing
        finally:
            await engine.dispose()

    before = len(asyncio.run(_rows(env, t.incidents)))
    found, missing = asyncio.run(go())
    assert missing is None
    incidents = asyncio.run(_rows(env, t.incidents))
    assert len(incidents) == before
    (inc,) = [i for i in incidents if i.id == found]
    assert inc.repeats == 1 and inc.last_repeat_at is not None
    audit = asyncio.run(_rows(env, t.audit_log, t.audit_log.c.action == "incident.repeat"))
    assert len(audit) == 1 and audit[0].new_value["repeats"] == 1 and audit[0].entity_id == str(inc.id)

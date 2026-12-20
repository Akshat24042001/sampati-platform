"""GET /api/v1/zones/states: Unknown (never Empty) without data or without a healthy camera."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.modules.access.permissions import SUPPORT, VIEWER
from backend.app.modules.cameras import service as cameras
from backend.app.modules.cameras.models import Camera
from backend.app.modules.rules import service as rules
from backend.app.modules.today.service import day_start
from backend.app.modules.zones import service as zones
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import vision_url
from contracts.db.tables import (
    camera_health_periods,
    vision_watermarks,
    zone_samples,
    zone_state_periods,
)
from contracts.vision import ZoneDef
from tools.seed_demo import ACTOR, FULL_VIEW, ZONE_KEY, ensure_site, seed

URL = "/api/v1/zones/states"


async def _write(
    db: str,
    site: uuid.UUID,
    camera: uuid.UUID,
    *,
    healthy: bool | None,
    state: str | None,
    seen_seconds_ago: float | None = 1.0,
) -> None:
    """Rows as vision writes them: open state period, open health period, camera watermark."""
    start = datetime.now(UTC) - timedelta(minutes=5)
    engine = create_async_engine(vision_url(db))
    async with engine.begin() as conn:
        if state:
            await conn.execute(
                insert(zone_state_periods).values(
                    site_id=site, zone_key=ZONE_KEY, state=state, started_at=start
                )
            )
        if healthy is not None:
            await conn.execute(
                insert(camera_health_periods).values(
                    site_id=site, camera_id=camera, healthy=healthy, started_at=start
                )
            )
        if seen_seconds_ago is not None:
            last = datetime.now(UTC) - timedelta(seconds=seen_seconds_ago)
            await conn.execute(insert(vision_watermarks).values(site_id=site, camera_id=camera, last_ts=last))
    await engine.dispose()


async def _get(env: Env, role: str = VIEWER) -> dict[str, object]:
    _, token = await env.login(await env.make_user(role))
    r = await env.client.get(URL, headers={"authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["error"] is None
    data: dict[str, object] = r.json()["data"]
    return data


def _only_zone(data: dict[str, object]) -> dict[str, object]:
    zones = data["zones"]
    assert isinstance(zones, list) and len(zones) == 1
    zone: dict[str, object] = zones[0]
    return zone


def test_no_data_is_unknown(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        zone = _only_zone(await _get(env))
        assert zone["state"] == "unknown" and zone["since"] is None and zone["periods"] == []

    run(fresh_db, scenario)


def test_empty_state_with_unhealthy_camera_is_unknown(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(fresh_db, uuid.UUID(ids["site"]), uuid.UUID(ids["camera"]), healthy=False, state="empty")
        zone = _only_zone(await _get(env))
        assert zone["state"] == "unknown"
        assert [p["state"] for p in zone["periods"]] == ["empty"]  # type: ignore[attr-defined]

    run(fresh_db, scenario)


def test_state_without_camera_health_is_unknown(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(
            fresh_db, uuid.UUID(ids["site"]), uuid.UUID(ids["camera"]), healthy=None, state="covered"
        )
        assert _only_zone(await _get(env))["state"] == "unknown"

    run(fresh_db, scenario)


def test_healthy_camera_shows_recorded_state(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(fresh_db, uuid.UUID(ids["site"]), uuid.UUID(ids["camera"]), healthy=True, state="short")
        data = await _get(env)
        zone = _only_zone(data)
        assert zone["state"] == "short" and zone["since"] is not None
        assert zone["zone_key"] == str(ZONE_KEY) and zone["min_people"] == 1

    run(fresh_db, scenario)


def test_healthy_camera_not_seen_recently_is_unknown(fresh_db: str) -> None:
    """vision stopped (clip ended or crashed): the last state must not stay on screen as Empty."""

    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(
            fresh_db,
            uuid.UUID(ids["site"]),
            uuid.UUID(ids["camera"]),
            healthy=True,
            state="empty",
            seen_seconds_ago=120.0,
        )
        assert _only_zone(await _get(env))["state"] == "unknown"

    run(fresh_db, scenario)


def test_watermark_ahead_of_now_is_unknown(fresh_db: str) -> None:
    """A clip replayed faster than real time stamps frames in the future: that is not a live camera."""

    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(
            fresh_db,
            uuid.UUID(ids["site"]),
            uuid.UUID(ids["camera"]),
            healthy=True,
            state="empty",
            seen_seconds_ago=-60.0,
        )
        assert _only_zone(await _get(env))["state"] == "unknown"

    run(fresh_db, scenario)


def test_healthy_camera_without_watermark_is_unknown(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        await _write(
            fresh_db,
            uuid.UUID(ids["site"]),
            uuid.UUID(ids["camera"]),
            healthy=True,
            state="empty",
            seen_seconds_ago=None,
        )
        assert _only_zone(await _get(env))["state"] == "unknown"

    run(fresh_db, scenario)


def test_zone_shows_the_latest_count_and_unknown_has_none(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        site, camera = uuid.UUID(ids["site"]), uuid.UUID(ids["camera"])
        await _write(fresh_db, site, camera, healthy=True, state="covered")
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            for minutes, count in ((3, 1), (1, 2)):
                ts = datetime.now(UTC) - timedelta(minutes=minutes)
                await conn.execute(
                    insert(zone_samples).values(
                        site_id=site, zone_key=ZONE_KEY, ts=ts, count=count, state="covered"
                    )
                )
        await engine.dispose()
        assert _only_zone(await _get(env))["count"] == 2

    run(fresh_db, scenario)


def test_unknown_zone_has_no_count(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        assert _only_zone(await _get(env))["count"] is None

    run(fresh_db, scenario)


def test_needs_incidents_view(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        r = await env.client.get(URL)
        assert r.status_code == 401
        _, token = await env.login(await env.make_user(SUPPORT))
        r = await env.client.get(URL, headers={"authorization": f"Bearer {token}"})
        assert r.status_code == 403

    run(fresh_db, scenario)


async def _two_camera_zone(db: str) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Publish a version whose zone has two cameras. Returns site, owner (lowest id) and the other camera."""
    engine = make_engine(get_settings().database_url(database=db))
    factory = make_session_factory(engine)
    async with factory() as session:
        site = await ensure_site(session)
        made = [
            await cameras.create_file_camera(session, site.id, n, "x.mp4", actor_label=ACTOR) for n in "AB"
        ]
        owner, other = sorted(c.id for c in made)
        draft = await rules.create_draft(session, site.id, actor_label=ACTOR)
        zone = ZoneDef(
            zone_id=str(ZONE_KEY), name="Whole view", polygon=FULL_VIEW,
            camera_ids=(str(other), str(owner)), min_people=1,
        )  # fmt: skip
        await zones.add_zone(session, draft.id, zone, actor_label=ACTOR)
        await rules.publish(session, draft.id, actor_label=ACTOR)
        await session.commit()
    await engine.dispose()
    return site.id, owner, other


def test_zone_trusts_only_its_owner_camera(fresh_db: str) -> None:
    """The owner (lowest id) is stale, the other camera is fresh: the zone is Unknown."""

    async def scenario(env: Env) -> None:
        site, owner, other = await _two_camera_zone(fresh_db)
        await _write(fresh_db, site, owner, healthy=True, state="empty", seen_seconds_ago=120.0)
        await _write_camera_only(fresh_db, site, other)
        assert _only_zone(await _get(env))["state"] == "unknown"

    run(fresh_db, scenario)


def test_zone_trusted_when_owner_is_fresh_even_if_other_is_stale(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site, owner, other = await _two_camera_zone(fresh_db)
        await _write(fresh_db, site, owner, healthy=True, state="short")
        await _write_camera_only(fresh_db, site, other, seen_seconds_ago=120.0)
        assert _only_zone(await _get(env))["state"] == "short"

    run(fresh_db, scenario)


def test_disabled_lowest_camera_is_not_the_owner(fresh_db: str) -> None:
    """vision skips disabled cameras, so the next enabled camera writes and owns the zone state."""

    async def scenario(env: Env) -> None:
        site, first, second = await _two_camera_zone(fresh_db)
        await _disable(fresh_db, first)
        await _write(fresh_db, site, second, healthy=True, state="short")
        assert _only_zone(await _get(env))["state"] == "short"

    run(fresh_db, scenario)


async def _disable(db: str, camera_id: uuid.UUID) -> None:
    engine = make_engine(get_settings().database_url(database=db))
    async with make_session_factory(engine)() as session:
        camera = await session.get(Camera, camera_id)
        assert camera is not None
        camera.enabled = False
        await session.commit()
    await engine.dispose()


async def _write_camera_only(
    db: str, site: uuid.UUID, camera: uuid.UUID, seen_seconds_ago: float = 1.0
) -> None:
    engine = create_async_engine(vision_url(db))
    async with engine.begin() as conn:
        await conn.execute(
            insert(camera_health_periods).values(
                site_id=site,
                camera_id=camera,
                healthy=True,
                started_at=datetime.now(UTC) - timedelta(minutes=5),
            )
        )
        last = datetime.now(UTC) - timedelta(seconds=seen_seconds_ago)
        await conn.execute(insert(vision_watermarks).values(site_id=site, camera_id=camera, last_ts=last))
    await engine.dispose()


def test_day_starts_at_midnight_in_the_site_time_zone() -> None:
    now = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)  # 01:30 on 19 December in Kolkata
    assert day_start(now, "Asia/Kolkata") == datetime(2026, 12, 18, 18, 30, tzinfo=UTC)
    assert day_start(now, "UTC") == datetime(2026, 12, 18, 0, 0, tzinfo=UTC)
    assert day_start(now, "Not/AZone") == datetime(2026, 12, 18, 18, 30, tzinfo=UTC)


def test_stalled_camera_zone_is_unknown_before_the_camera_is_flagged(fresh_db: str) -> None:
    """Vision's first move in a stall (P3-03): the zone's open period turns Unknown after the 3 s smoothing
    window, while the camera still counts as healthy and seen. The screen must say Unknown, not Covered."""

    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        site, camera = uuid.UUID(ids["site"]), uuid.UUID(ids["camera"])
        now = datetime.now(UTC)
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            for state, began, ended in (
                ("covered", now - timedelta(minutes=5), now - timedelta(seconds=9)),
                ("unknown", now - timedelta(seconds=9), None),
            ):
                await conn.execute(
                    insert(zone_state_periods).values(
                        site_id=site, zone_key=ZONE_KEY, state=state, started_at=began, ended_at=ended
                    )
                )
            await conn.execute(
                insert(camera_health_periods).values(
                    site_id=site, camera_id=camera, healthy=True, started_at=now - timedelta(minutes=5)
                )
            )
            await conn.execute(
                insert(vision_watermarks).values(
                    site_id=site, camera_id=camera, last_ts=now - timedelta(seconds=12)
                )
            )
        await engine.dispose()
        zone = _only_zone(await _get(env))
        assert zone["state"] == "unknown"
        assert [p["state"] for p in zone["periods"]] == ["covered", "unknown"]  # type: ignore[attr-defined]

    run(fresh_db, scenario)

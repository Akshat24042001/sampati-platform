"""GET /api/v1/zones/states: Unknown (never Empty) without data or without a healthy camera."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.access.permissions import SUPPORT, VIEWER
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import vision_url
from contracts.db.tables import camera_health_periods, vision_watermarks, zone_state_periods
from tools.seed_demo import ZONE_KEY, seed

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


def test_needs_incidents_view(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        r = await env.client.get(URL)
        assert r.status_code == 401
        _, token = await env.login(await env.make_user(SUPPORT))
        r = await env.client.get(URL, headers={"authorization": f"Bearer {token}"})
        assert r.status_code == 403

    run(fresh_db, scenario)

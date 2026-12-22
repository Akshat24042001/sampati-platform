"""GET /api/v1/insights: local days, zeros filled, unknown left out, periods clipped, range limit."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.access.permissions import SUPPORT, VIEWER
from backend.app.modules.insights.service import alert_kind
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, vision_url
from contracts.db.tables import camera_health_periods, zone_samples, zone_state_periods
from tools.seed_demo import ZONE_KEY, seed

URL = "/api/v1/insights"
IST = timedelta(hours=5, minutes=30)
HOUR = 3600.0


def local(text: str) -> datetime:
    """A wall clock time in Asia/Kolkata, as UTC."""
    return datetime.fromisoformat(text).replace(tzinfo=UTC) - IST


async def _rows(db: str, table: Any, rows: list[dict[str, Any]]) -> None:
    engine = create_async_engine(vision_url(db))
    async with engine.begin() as conn:
        await conn.execute(insert(table), rows)
    await engine.dispose()


async def _get(env: Env, params: dict[str, str], role: str = VIEWER) -> tuple[int, dict[str, Any]]:
    _, token = await env.login(await env.make_user(role))
    r = await env.client.get(URL, params=params, headers={"authorization": f"Bearer {token}"})
    body: dict[str, Any] = r.json()
    return r.status_code, body


def _span(start: str, end: str | None) -> dict[str, datetime | None]:
    return {"started_at": local(start), "ended_at": None if end is None else local(end)}


async def _alert(db: str, site: uuid.UUID, opened: datetime, **over: Any) -> None:
    values = incident_values(site, opened_at=opened, condition_since=opened, subject_id=ZONE_KEY, **over)
    await insert_incident(db, values)


def test_days_are_local_and_zeros_are_filled(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = uuid.UUID((await seed(fresh_db))["site"])
        # 18:00 UTC on 3 Dec is 23:30 local (3 Dec); 19:00 UTC is 00:30 local on 4 Dec.
        await _alert(fresh_db, site, datetime(2026, 12, 3, 18, tzinfo=UTC), severity="high")
        await _alert(fresh_db, site, datetime(2026, 12, 3, 19, tzinfo=UTC), severity="medium")
        status, body = await _get(env, {"from": "2026-12-01", "to": "2026-12-07"})
        assert status == 200 and body["error"] is None
        days = {d["day"]: d for d in body["data"]["per_day"]}
        assert len(days) == 7
        assert days["2026-12-03"] == {"day": "2026-12-03", "high": 1, "medium": 0, "low": 0}
        assert days["2026-12-04"] == {"day": "2026-12-04", "high": 0, "medium": 1, "low": 0}
        assert days["2026-12-01"]["high"] == days["2026-12-01"]["medium"] == days["2026-12-01"]["low"] == 0
        assert body["data"]["totals"]["alerts"] == 2 and body["data"]["totals"]["high"] == 1

    run(fresh_db, scenario)


def test_previous_period_and_acknowledge_totals(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = uuid.UUID((await seed(fresh_db))["site"])
        opened = local("2026-12-10T09:00:00")
        acked = opened + timedelta(minutes=10)
        await _alert(fresh_db, site, opened, acknowledged_at=acked, mark="false_alert")
        await _alert(fresh_db, site, opened + timedelta(hours=1), mark="real")
        await _alert(fresh_db, site, local("2026-12-02T09:00:00"))
        _, body = await _get(env, {"from": "2026-12-08", "to": "2026-12-14"})
        totals, previous = body["data"]["totals"], body["data"]["previous"]
        assert totals["alerts"] == 2 and previous["alerts"] == 1
        assert totals["acknowledged_share"] == 0.5
        assert totals["median_minutes_to_acknowledge"] == pytest.approx(10.0)
        assert totals["false_alarm_share"] == 0.5
        assert previous["median_minutes_to_acknowledge"] is None and previous["false_alarm_share"] is None

    run(fresh_db, scenario)


def test_type_zone_and_filters(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = uuid.UUID((await seed(fresh_db))["site"])
        at = local("2026-12-05T10:00:00")
        await _alert(fresh_db, site, at, compare="gt", threshold=0.0, severity="low")
        await _alert(fresh_db, site, at + timedelta(minutes=1), measure="people_missing_ppe", compare="gt")
        await insert_incident(fresh_db, incident_values(site, opened_at=at, condition_since=at))
        _, body = await _get(env, {"from": "2026-12-05", "to": "2026-12-05"})
        kinds = {k["kind"]: k["alerts"] for k in body["data"]["by_type"]}
        assert kinds == {"someone_entered": 1, "safety_kit": 1, "nobody_there": 1}
        zones = body["data"]["by_zone"]
        assert zones[0] == {"zone_key": str(ZONE_KEY), "name": "Whole view", "alerts": 2}
        assert zones[1]["name"] is None
        _, only = await _get(env, {"from": "2026-12-05", "to": "2026-12-05", "zone_key": str(ZONE_KEY)})
        assert only["data"]["totals"]["alerts"] == 2
        _, low = await _get(env, {"from": "2026-12-05", "to": "2026-12-05", "severity": "low"})
        assert low["data"]["totals"]["alerts"] == 1

    run(fresh_db, scenario)


def test_unknown_samples_are_left_out_of_busy_hours(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        site = uuid.UUID(ids["site"])
        base = local("2026-12-05T14:00:00")
        rows = [
            {"site_id": site, "zone_key": ZONE_KEY, "ts": base + timedelta(minutes=m), "count": c, "state": s}
            for m, c, s in ((1, 2, "covered"), (2, 4, "covered"), (3, None, "unknown"))
        ]
        await _rows(fresh_db, zone_samples, rows)
        _, body = await _get(env, {"from": "2026-12-05", "to": "2026-12-05"})
        zone = body["data"]["busy_hours"][0]
        assert zone["name"] == "Whole view" and len(zone["hours"]) == 24
        assert zone["hours"][14] == pytest.approx(3.0)
        assert zone["hours"][13] is None
        assert zone["known_share"] == pytest.approx(2 / 3)

    run(fresh_db, scenario)


def test_periods_are_clipped_and_gaps_are_unknown(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        ids = await seed(fresh_db)
        site, camera = uuid.UUID(ids["site"]), uuid.UUID(ids["camera"])
        z = {"site_id": site, "zone_key": ZONE_KEY}
        periods = [
            ("covered", "2026-11-30T12:00:00", "2026-12-01T06:00:00"),
            ("empty", "2026-12-01T06:00:00", "2026-12-01T12:00:00"),
            ("short", "2026-12-01T18:00:00", None),
        ]
        await _rows(fresh_db, zone_state_periods, [{**z, "state": s, **_span(a, b)} for s, a, b in periods])
        health = {"site_id": site, "camera_id": camera}
        healthy = [(True, "2026-12-01T00:00:00", "2026-12-01T18:00:00"), (False, "2026-12-01T18:00:00", None)]
        await _rows(
            fresh_db, camera_health_periods, [{**health, "healthy": h, **_span(a, b)} for h, a, b in healthy]
        )
        _, body = await _get(env, {"from": "2026-12-01", "to": "2026-12-01"})
        states = {s["state"]: s["seconds"] for s in body["data"]["state_time"][0]["states"]}
        assert states["covered"] == pytest.approx(6 * HOUR)
        assert states["empty"] == pytest.approx(6 * HOUR)
        assert states["short"] == pytest.approx(6 * HOUR)
        assert states["unknown"] == pytest.approx(6 * HOUR)
        uptime = body["data"]["camera_uptime"]
        assert uptime[0]["camera_id"] == str(camera) and uptime[0]["healthy_share"] == pytest.approx(0.75)

    run(fresh_db, scenario)


def test_range_limit_and_order_are_refused(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        status, body = await _get(env, {"from": "2026-01-01", "to": "2026-12-31"})
        assert status == 400 and body == {"data": None, "error": "Pick at most 92 days."}
        status, body = await _get(env, {"from": "2026-12-05", "to": "2026-12-01"})
        assert status == 400 and body["error"] == "The start date must be on or before the end date."

    run(fresh_db, scenario)


def test_any_signed_in_role_reads_but_not_support(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        params = {"from": "2026-12-01", "to": "2026-12-01"}
        assert (await env.client.get(URL, params=params)).status_code == 401
        status, _ = await _get(env, params, role=SUPPORT)
        assert status == 403
        status, _ = await _get(env, params)
        assert status == 200

    run(fresh_db, scenario)


@pytest.mark.parametrize(
    ("measure", "compare", "threshold", "kind"),
    [
        ("people_in_zone", "gt", 0, "someone_entered"),
        ("people_in_zone", "gte", 1, "someone_entered"),
        ("people_in_zone", "lt", 1, "nobody_there"),
        ("people_in_zone", "lte", 0, "nobody_there"),
        ("people_in_zone", "gt", 4, "too_many"),
        ("people_in_zone", "lt", 3, "too_few"),
        ("people_still_in_zone", "gt", 0, "not_moving"),
        ("camera_health", "eq", 0, "camera"),
        ("people_in_zone", "eq", 2, "exact_count"),
        ("people_in_zone", "between", 2, "other"),
    ],
)
def test_alert_kind(measure: str, compare: str, threshold: float, kind: str) -> None:
    assert alert_kind(measure, compare, threshold) == kind

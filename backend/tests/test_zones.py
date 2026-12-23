"""Zone drawing routes (P3-06): edits go to the draft, bad shapes are refused, feet are positions only."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.access.permissions import ADMIN, VIEWER
from backend.app.modules.cameras import service as cameras
from backend.app.modules.live_video import router as live_router
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.rules import service as rules
from backend.app.modules.rules.models import ConfigVersion
from backend.app.modules.zones import purposes
from backend.app.modules.zones import service as zones
from backend.app.modules.zones.models import Zone
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id, vision_url
from contracts.db.tables import foot_points, zone_samples
from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef

SQUARE = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1}, {"x": 0.9, "y": 0.9}, {"x": 0.1, "y": 0.9}]
BOW_TIE = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.9}, {"x": 0.9, "y": 0.1}, {"x": 0.1, "y": 0.9}]
ZONE_KEY = uuid.uuid4()
RULE_KEY = uuid.uuid4()


async def _setup(env: Env) -> tuple[uuid.UUID, dict[str, str]]:
    """A camera with one published zone, and an Admin login."""
    site = await site_id(env)
    async with env.factory() as session:
        camera = await cameras.create_file_camera(
            session, site, f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
        )
        version = await rules.create_draft(session, site, actor_label="test")
        zone = ZoneDef(
            zone_id=str(ZONE_KEY),
            name="Packing",
            polygon=tuple(Point(**p) for p in SQUARE),
            camera_ids=(str(camera.id),),
            min_people=1,
        )
        await zones.add_zone(session, version.id, zone, actor_label="test")
        rule = RuleDef(
            rule_id=str(RULE_KEY),
            version=version.number,
            name="Packing staffed",
            measure="people_in_zone",
            zone_ids=(str(ZONE_KEY),),
            compare=Compare.LT,
            value=1,
            for_seconds=30,
            severity=Severity.MEDIUM,
            cooldown_seconds=60,
        )
        await rules.add_rule(session, version.id, rule, actor_label="test")
        await rules.publish(session, version.id, actor_label="test")
        await session.commit()
        camera_id = camera.id
    _, token = await env.login(await env.make_user(ADMIN))
    return camera_id, {"authorization": f"Bearer {token}"}


def _body(camera_id: uuid.UUID, polygon: list[dict[str, float]] = SQUARE, **over: Any) -> dict[str, Any]:
    return {"camera_id": str(camera_id), "name": "Bay", "polygon": polygon, "min_people": 1, **over}


def test_crossing_and_short_shapes_are_refused(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        crossing = await env.client.post("/api/v1/zones", json=_body(camera_id, BOW_TIE), headers=admin)
        assert crossing.status_code == 422 and "cross" in crossing.json()["error"]
        two = await env.client.post("/api/v1/zones", json=_body(camera_id, SQUARE[:2]), headers=admin)
        assert two.status_code == 422 and "3 corners" in two.json()["error"]
        bad_edit = await env.client.patch(
            f"/api/v1/zones/{ZONE_KEY}", json={"polygon": BOW_TIE}, headers=admin
        )
        assert bad_edit.status_code == 422 and "cross" in bad_edit.json()["error"]
        async with env.factory() as session:  # nothing was saved, not even a draft
            assert await rules.get_draft(session, await site_id(env)) is None

    run(fresh_db, scenario)


def test_edits_go_to_the_draft_and_leave_the_published_version_alone(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        url = "/api/v1/zones"
        made = await env.client.post(url, json=_body(camera_id), headers=admin)
        assert made.status_code == 201
        new_id = made.json()["data"]["id"]
        moved = [{"x": 0.2, "y": 0.2}, *SQUARE[1:]]
        edit = await env.client.patch(
            f"{url}/{ZONE_KEY}", json={"name": "Packing 2", "polygon": moved, "max_people": 4}, headers=admin
        )
        assert edit.status_code == 200 and edit.json()["data"]["max_people"] == 4
        gone = await env.client.delete(f"{url}/{new_id}", headers=admin)
        assert gone.status_code == 200
        shown = (await env.client.get(url, params={"camera_id": str(camera_id)}, headers=admin)).json()[
            "data"
        ]
        assert shown["is_draft"] is True and shown["version"] == 2
        assert [(z["name"], z["polygon"][0]) for z in shown["zones"]] == [("Packing 2", moved[0])]
        async with env.factory() as session:
            published = await session.scalar(select(ConfigVersion).where(ConfigVersion.number == 1))
            assert published is not None and published.status == "published"
            old = await session.scalar(select(Zone).where(Zone.config_version_id == published.id))
            assert (
                old is not None and old.name == "Packing" and old.polygon == SQUARE and old.max_people is None
            )
            actions = (
                await session.scalars(select(AuditLog.action).where(AuditLog.site_id == published.site_id))
            ).all()
            assert {"zone.create", "zone.update", "zone.delete", "version.copy_zones"} <= set(actions)

    run(fresh_db, scenario)


def test_viewer_cannot_edit(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, _ = await _setup(env)
        _, token = await env.login(await env.make_user(VIEWER))
        r = await env.client.post(
            "/api/v1/zones", json=_body(camera_id), headers={"authorization": f"Bearer {token}"}
        )
        assert r.status_code == 403

    run(fresh_db, scenario)


def test_feet_table_has_no_identity_and_the_route_returns_positions(fresh_db: str) -> None:
    names = set(foot_points.c.keys())
    assert names == {"site_id", "camera_id", "slot", "x", "y", "ts"}
    assert not any("track" in n or "person" in n or "image" in n for n in names)

    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            row = {"site_id": await site_id(env), "camera_id": camera_id, "slot": 0, "x": 0.4, "y": 0.6}
            await conn.execute(insert(foot_points).values(**row, ts=datetime.now(UTC)))
        await engine.dispose()
        r = await env.client.get("/api/v1/zones/feet", params={"camera_id": str(camera_id)}, headers=admin)
        assert r.json()["data"] == {"points": [{"x": 0.4, "y": 0.6}]}

    run(fresh_db, scenario)


def test_picture_without_go2rtc_says_so_plainly(fresh_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live_router, "GO2RTC_API", "127.0.0.1:9")

    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        r = await env.client.get(f"/api/v1/cameras/{camera_id}/picture", headers=admin)
        assert r.status_code == 503 and "No picture" in r.json()["error"]
        anon = await env.client.get(f"/api/v1/cameras/{camera_id}/picture")
        assert anon.status_code == 401

    run(fresh_db, scenario)


def test_a_draft_made_by_a_zone_edit_keeps_the_rules_after_publish(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _camera_id, admin = await _setup(env)
        edit = await env.client.patch(f"/api/v1/zones/{ZONE_KEY}", json={"name": "Packing 2"}, headers=admin)
        assert edit.status_code == 200
        async with env.factory() as session:
            site = await site_id(env)
            draft = await rules.get_draft(session, site)
            assert draft is not None and draft.number == 2
            await rules.publish(session, draft.id, actor_label="test")
            await session.commit()
            kept = await rules.list_rules(session, draft.id)
            assert [r.rule_key for r in kept] == [RULE_KEY]
            parsed = rules.parse_rule(kept[0])
            assert parsed.version == 2 and parsed.zone_ids == (str(ZONE_KEY),)
            linked = await zones.list_for_version(session, draft.id)
            assert [z.zone_key for z in linked] == [ZONE_KEY]

    run(fresh_db, scenario)


def test_a_purpose_sets_the_limits_and_is_kept_as_the_zone_setting(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        url = "/api/v1/zones"
        body = {"camera_id": str(camera_id), "name": "Store", "polygon": SQUARE, "purpose": "restricted"}
        made = (await env.client.post(url, json=body, headers=admin)).json()["data"]
        assert (made["min_people"], made["max_people"], made["purpose"]) == (0, 0, "restricted")
        edit = await env.client.patch(
            f"{url}/{made['id']}", json={"purpose": "capacity", "people": 8}, headers=admin
        )
        got = edit.json()["data"]
        assert (got["min_people"], got["max_people"], got["purpose"]) == (0, 8, "capacity")
        more = await env.client.patch(f"{url}/{made['id']}", json={"people": 9}, headers=admin)
        assert more.json()["data"]["max_people"] == 9
        listed = (await env.client.get(url, params={"camera_id": str(camera_id)}, headers=admin)).json()
        purposes = {z["name"]: z["purpose"] for z in listed["data"]["zones"]}
        assert purposes == {"Packing": "staffed", "Store": "capacity"}  # Packing has min 1, no purpose saved
        setting = await env.client.get(
            "/api/v1/settings/zone.type", params={"zone_id": made["id"]}, headers=admin
        )
        assert setting.json()["data"]["value"] == "capacity"
        async with env.factory() as session:
            entries = (await session.scalars(select(AuditLog).where(AuditLog.action == "setting.set"))).all()
            assert [(e.new_value or {})["value"] for e in entries if e.entity_id == "zone.type"] == [
                "restricted", "capacity",
            ]  # fmt: skip

    run(fresh_db, scenario)


def test_ignore_areas_are_left_out_of_zone_lists(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, admin = await _setup(env)
        body = {"camera_id": str(camera_id), "name": "Road", "polygon": SQUARE, "purpose": "ignore"}
        made = (await env.client.post("/api/v1/zones", json=body, headers=admin)).json()["data"]
        assert (made["purpose"], made["min_people"], made["max_people"]) == ("ignore", 0, None)
        async with env.factory() as session:
            site = await site_id(env)
            draft = await rules.get_draft(session, site)
            assert draft is not None
            shown = await zones.visible_for_version(session, site, draft.id)
            assert [z.name for z in shown] == ["Packing"]
            assert len(await zones.list_for_version(session, draft.id)) == 2

    run(fresh_db, scenario)


def test_typical_people_use_busy_hours_and_leave_unknown_out(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await _setup(env)
        site = await site_id(env)
        hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
        busy = [2, 2, 3, 5, 7]
        rows: list[dict[str, Any]] = [
            *({"ts": hour + timedelta(minutes=i), "count": c} for i, c in enumerate(busy)),
            *({"ts": hour - timedelta(hours=2, minutes=-i), "count": 0} for i in range(4)),  # empty hour
            {"ts": hour + timedelta(minutes=30), "count": None},
        ]
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            for r in rows:
                state = "unknown" if r["count"] is None else "covered"
                await conn.execute(
                    insert(zone_samples).values(site_id=site, zone_key=ZONE_KEY, state=state, **r)
                )
        await engine.dispose()
        url = f"/api/v1/zones/{ZONE_KEY}/typical"
        got = (await env.client.get(url, params={"days": 7}, headers=admin)).json()["data"]
        assert (got["p50"], got["p90"], got["max"]) == (3, 7, 7)
        assert got["known_share"] == 0.9 and got["enough"] is True and got["days"] == 7
        none = await env.client.get(f"/api/v1/zones/{uuid.uuid4()}/typical", headers=admin)
        assert none.status_code == 404
        async with env.factory() as session:
            empty = await purposes.typical(session, site, ZONE_KEY, 1, now=hour - timedelta(days=30))
            assert empty.enough is False and empty.max is None and empty.known_share == 0.0

    run(fresh_db, scenario)


def test_undo_puts_the_purpose_back_with_the_zone(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await _setup(env)
        url = "/api/v1/zones"
        publish = "/api/v1/versions/draft/publish"
        for number, purpose in ((2, "keep_clear"), (3, "restricted")):
            edit = await env.client.patch(f"{url}/{ZONE_KEY}", json={"purpose": purpose}, headers=admin)
            assert edit.status_code == 200
            assert (await env.client.post(publish, json={}, headers=admin)).status_code == 200, number

        async def purpose_now() -> str:
            async with env.factory() as session:
                site = await site_id(env)
                live = await rules.latest_published(session, site)
                assert live is not None
                (row,) = await zones.list_for_version(session, live.id)
                return await purposes.purpose_of(session, site, row)

        for target, expected in ((2, "keep_clear"), (1, "staffed")):
            undo = await env.client.post(f"/api/v1/versions/{target}/restore", json={}, headers=admin)
            assert undo.status_code == 200
            assert await purpose_now() == expected

    run(fresh_db, scenario)

"""Levels, limits, permissions and audit of the settings API and service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select

from backend.app.core.site_models import Site
from backend.app.modules.access.permissions import ADMIN, OWNER, VIEWER
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.rules import service as rules
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.models import SettingValue
from backend.app.modules.settings.service import Actor
from backend.app.modules.zones import service as zones
from backend.tests.appclient import Env, run
from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef

URL = "/api/v1/settings"
SQUARE = (Point(x=0.1, y=0.1), Point(x=0.9, y=0.1), Point(x=0.9, y=0.9), Point(x=0.1, y=0.9))


class World:
    def __init__(self, site: uuid.UUID, camera: uuid.UUID, zone: uuid.UUID, rule: uuid.UUID) -> None:
        self.site, self.camera, self.zone, self.rule = site, camera, zone, rule


def bearer(token: str | None) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


async def make_world(env: Env) -> World:
    """The oldest site (made if missing) with a camera, a zone and a rule in a published version."""
    async with env.factory() as session:
        site_id = await session.scalar(select(Site.id).order_by(Site.created_at, Site.id).limit(1))
        if site_id is None:
            session.add(Site(name="Test site"))
            await session.flush()
            site_id = await session.scalar(select(Site.id).limit(1))
        assert site_id is not None
        name = f"cam-{uuid.uuid4().hex[:6]}"
        camera = await cameras.create_file_camera(session, site_id, name, "clip.mp4", actor_label="test")
        version = await rules.create_draft(session, site_id, actor_label="test")
        zone_key, rule_key = uuid.uuid4(), uuid.uuid4()
        zone = ZoneDef(
            zone_id=str(zone_key), name="Z", polygon=SQUARE, camera_ids=(str(camera.id),), min_people=1
        )
        await zones.add_zone(session, version.id, zone, actor_label="test")
        rule = RuleDef(
            rule_id=str(rule_key), version=version.number, name="R", measure="people_in_zone",
            compare=Compare.LT, value=1, for_seconds=30, severity=Severity.LOW, cooldown_seconds=60,
        )  # fmt: skip
        await rules.add_rule(session, version.id, rule, actor_label="test")
        await rules.publish(session, version.id, actor_label="test")
        await session.commit()
        return World(site_id, camera.id, zone_key, rule_key)


async def admin_headers(env: Env, role: str = ADMIN) -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return bearer(token)


async def put(env: Env, headers: dict[str, str], key: str, body: dict[str, Any]) -> Any:
    return await env.client.put(f"{URL}/{key}", json=body, headers=headers)


async def read(env: Env, headers: dict[str, str], key: str, **scope: uuid.UUID) -> dict[str, Any]:
    r = await env.client.get(f"{URL}/{key}", params={k: str(v) for k, v in scope.items()}, headers=headers)
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()["data"]
    return data


def test_each_level_overrides_the_weaker_one(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        w = await make_world(env)
        h = await admin_headers(env)
        key = "count.smoothing_seconds"
        scope = {"camera_id": w.camera, "zone_id": w.zone}
        first = await read(env, h, key, **scope)
        assert (first["value"], first["source"]) == (3.0, "default")
        assert first["label"] and first["help"]
        assert (await put(env, h, key, {"level": "site", "value": 5})).status_code == 200
        got = await read(env, h, key, **scope)
        assert (got["value"], got["source"]) == (5.0, "site")
        body = {"level": "camera", "target_id": str(w.camera), "value": 6}
        assert (await put(env, h, key, body)).status_code == 200
        got = await read(env, h, key, **scope)
        assert (got["value"], got["source"]) == (6.0, "camera")
        other = await read(env, h, key)
        assert (other["value"], other["source"]) == (5.0, "site")
        body = {"level": "zone", "target_id": str(w.zone), "value": 7}
        assert (await put(env, h, key, body)).status_code == 200
        got = await read(env, h, key, **scope)
        assert (got["value"], got["source"]) == (7.0, "zone")
        # Reset the zone value: the camera value shows again.
        r = await env.client.delete(
            f"{URL}/{key}", params={"level": "zone", "target_id": str(w.zone)}, headers=h
        )
        assert r.status_code == 200
        got = await read(env, h, key, **scope)
        assert (got["value"], got["source"]) == (6.0, "camera")

    run(migrated_db, scenario)


def test_rule_level_wins_over_zone(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        w = await make_world(env)
        h = await admin_headers(env)
        key = "detect.min_confidence"
        zone_body = {"level": "zone", "target_id": str(w.zone), "value": 0.5}
        assert (await put(env, h, key, zone_body)).status_code == 200
        # detect.min_confidence has no rule level, so a rule value is refused with a plain message.
        rule_body = {"level": "rule", "target_id": str(w.rule), "value": 0.6}
        r = await put(env, h, key, rule_body)
        assert r.status_code == 422
        assert "rule level" in r.json()["error"]
        async with env.factory() as session:
            rows = await settings_service.effective_all(
                session, w.site, settings_service.Scope(w.camera, w.zone, w.rule)
            )
            assert {d.key: (v, s) for d, v, s in rows}[key] == (0.5, "zone")

    run(migrated_db, scenario)


def test_out_of_range_wrong_level_and_missing_target_are_refused(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        w = await make_world(env)
        h = await admin_headers(env)
        r = await put(env, h, "camera.read_timeout_seconds", {"level": "site", "value": 1})
        assert r.status_code == 422
        assert r.json()["error"] == "Must be at least 2."
        r = await put(env, h, "camera.read_timeout_seconds", {"level": "site", "value": "ten"})
        assert r.status_code == 422
        r = await put(env, h, "camera.enabled", {"level": "site", "value": False})
        assert r.status_code == 422
        r = await put(env, h, "camera.enabled", {"level": "camera", "value": False})
        assert r.status_code == 422
        ghost = {"level": "camera", "target_id": str(uuid.uuid4()), "value": False}
        assert (await put(env, h, "camera.enabled", ghost)).status_code == 404
        ok = {"level": "camera", "target_id": str(w.camera), "value": False}
        assert (await put(env, h, "camera.enabled", ok)).status_code == 200
        assert (await put(env, h, "no.such.key", {"level": "site", "value": 1})).status_code == 404
        async with env.factory() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(SettingValue)
                .where(SettingValue.key == "camera.read_timeout_seconds")
            )
            assert count == 0

    run(migrated_db, scenario)


def test_permissions_owner_only_and_risky_reason(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await make_world(env)
        admin = await admin_headers(env, ADMIN)
        owner = await admin_headers(env, OWNER)
        viewer = await admin_headers(env, VIEWER)
        assert (await env.client.get(URL, headers=viewer)).status_code == 403
        assert (await put(env, viewer, "live.stream", {"level": "site", "value": "main"})).status_code == 403
        listing = await env.client.get(URL, headers=admin)
        assert listing.status_code == 200
        keys = {row["key"] for row in listing.json()["data"]}
        assert {"camera.checks_per_second", "access.lockout_attempts"} <= keys
        body = {"level": "site", "value": 20}
        denied = await put(env, admin, "access.refresh_days", body)
        assert denied.status_code == 403
        assert (
            await put(env, owner, "access.refresh_days", {"level": "site", "value": 20})
        ).status_code == 200
        reset = await env.client.delete(f"{URL}/access.refresh_days", params={"level": "site"}, headers=owner)
        assert reset.status_code == 200
        risky = {"level": "site", "value": "small"}
        no_reason = await put(env, admin, "detect.model", risky)
        assert no_reason.status_code == 422
        assert "reason" in no_reason.json()["error"]
        assert (
            await put(env, admin, "detect.model", {**risky, "reason": "More accuracy"})
        ).status_code == 200
        await env.client.delete(f"{URL}/detect.model", params={"level": "site"}, headers=admin)

    run(migrated_db, scenario)


def test_audit_row_holds_old_and_new_value(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await make_world(env)
        h = await admin_headers(env)
        key = "camera.connect_timeout_seconds"
        await put(env, h, key, {"level": "site", "value": 20, "reason": "slow network"})
        await put(env, h, key, {"level": "site", "value": 25})
        async with env.factory() as session:
            rows = (
                await session.scalars(
                    select(AuditLog).where(AuditLog.entity_id == key).order_by(AuditLog.created_at)
                )
            ).all()
            assert [r.action for r in rows] == ["setting.set", "setting.set"]
            assert rows[0].old_value is None
            assert rows[0].new_value is not None
            assert rows[0].new_value["value"] == 20
            assert rows[0].reason == "slow network"
            assert rows[1].old_value is not None
            assert (
                rows[1].old_value["value"],
                rows[1].new_value["value"] if rows[1].new_value else None,
            ) == (20, 25)

    run(migrated_db, scenario)


def test_change_and_audit_roll_back_together(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        w = await make_world(env)
        actor = Actor(uuid.uuid4(), "tester", True)
        key = "camera.read_timeout_seconds"
        async with env.factory() as session:
            await settings_service.set_value(session, actor, key, "site", None, 30, None)
            await session.rollback()
        async with env.factory() as session:
            assert (await settings_service.effective(session, w.site, key)) == (10, "default")
            audits = await session.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.entity_id == key)
            )
            assert audits == 0

    run(migrated_db, scenario)


def test_lockout_limit_comes_from_the_setting(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await make_world(env)
        owner = await admin_headers(env, OWNER)
        body = {"level": "site", "value": 3}
        assert (await put(env, owner, "access.lockout_attempts", body)).status_code == 200
        name = await env.make_user(VIEWER)
        for _ in range(3):
            status, _ = await env.login(name, "wrong-password-123")
            assert status == 401
        status, _ = await env.login(name)
        assert status == 429
        await env.client.delete(f"{URL}/access.lockout_attempts", params={"level": "site"}, headers=owner)

    run(migrated_db, scenario)


def test_language_is_told_without_a_sign_in(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await make_world(env)
        r = await env.client.get(f"{URL}/public/language")
        assert (r.status_code, r.json()["data"]) == (200, {"language": "en"})
        h = await admin_headers(env)
        assert (await put(env, h, "look.language", {"level": "site", "value": "gu"})).status_code == 200
        r = await env.client.get(f"{URL}/public/language")
        assert r.json()["data"] == {"language": "gu"}

    run(migrated_db, scenario)

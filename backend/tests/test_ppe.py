"""Safety kit routes (D38): defaults seeded once, add and edit audited, Owner and Admin only, Test now."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select, update

from backend.app.modules.access.permissions import ADMIN, SUPERVISOR
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.ppe.models import PpeTest
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.version_helpers import ZONE_KEY, setup_published


async def _headers(env: Env, role: str) -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return {"Authorization": f"Bearer {token}"}


async def _camera(env: Env) -> uuid.UUID:
    async with env.factory() as session:
        camera = await cameras.create_file_camera(
            session, await site_id(env), f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
        )
        await session.commit()
        return camera.id


async def _actions(env: Env, prefix: str) -> list[str]:
    async with env.factory() as session:
        rows = await session.scalars(select(AuditLog.action).where(AuditLog.action.like(f"{prefix}%")))
        return list(rows)


def test_items_are_seeded_added_and_edited(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await site_id(env)
        headers = await _headers(env, ADMIN)
        first = (await env.client.get("/api/v1/ppe/items", headers=headers)).json()["data"]
        names = [i["name"] for i in first]
        assert {"Helmet", "Safety vest", "Goggles", "Gloves", "Safety shoes"} <= set(names)
        assert all(i["preview"] for i in first)
        again = (await env.client.get("/api/v1/ppe/items", headers=headers)).json()["data"]
        assert len(again) == len(first)
        made = await env.client.post(
            "/api/v1/ppe/items",
            json={"name": "Ear muffs", "words": "ear muffs", "body_area": "head"},
            headers=headers,
        )
        assert made.status_code == 201
        item = made.json()["data"]
        assert item["words"] == "ear muffs." and item["enabled"] is True
        twin = await env.client.post(
            "/api/v1/ppe/items",
            json={"name": "Ear muffs", "words": "x", "body_area": "head"},
            headers=headers,
        )
        assert twin.status_code == 409
        off = await env.client.patch(
            f"/api/v1/ppe/items/{item['id']}", json={"enabled": False}, headers=headers
        )
        assert off.status_code == 200 and off.json()["data"]["enabled"] is False
        bad = await env.client.post(
            "/api/v1/ppe/items", json={"name": "Dots", "words": "...", "body_area": "head"}, headers=headers
        )
        assert bad.status_code == 422
        actions = await _actions(env, "ppe_item.")
        assert actions.count("ppe_item.create") == len(first) + 1
        assert "ppe_item.update" in actions

    run(migrated_db, scenario)


def test_only_owner_and_admin(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await site_id(env)
        assert (await env.client.get("/api/v1/ppe/items")).status_code == 401
        refused = await env.client.get("/api/v1/ppe/items", headers=await _headers(env, SUPERVISOR))
        assert refused.status_code == 403

    run(migrated_db, scenario)


def test_test_now_request_result_and_picture(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_PPE_TEST_DIR", str(tmp_path))

    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        headers = await _headers(env, ADMIN)
        items = (await env.client.get("/api/v1/ppe/items", headers=headers)).json()["data"]
        helmet = items[0]["id"]
        made = await env.client.post(
            "/api/v1/ppe/test", json={"camera_id": str(camera), "item_ids": [helmet]}, headers=headers
        )
        assert made.status_code == 201
        test = made.json()["data"]
        assert test["status"] == "pending" and test["people"] is None and not test["has_picture"]
        picture = await env.client.get(f"/api/v1/ppe/test/{test['id']}/picture", headers=headers)
        assert picture.status_code == 404
        # vision answers: the row is filled and the picture written
        async with env.factory() as session:
            await session.execute(
                update(PpeTest)
                .where(PpeTest.id == uuid.UUID(test["id"]))
                .values(status="done", result={"people": [{"number": 1, "items": {helmet: False}}]})
            )
            await session.commit()
        (tmp_path / f"{test['id']}.jpg").write_bytes(b"\xff\xd8jpeg")
        done = (await env.client.get(f"/api/v1/ppe/test/{test['id']}", headers=headers)).json()["data"]
        assert done["status"] == "done" and done["has_picture"]
        assert done["people"] == [{"number": 1, "items": {helmet: False}}]
        picture = await env.client.get(f"/api/v1/ppe/test/{test['id']}/picture", headers=headers)
        assert picture.status_code == 200 and picture.content == b"\xff\xd8jpeg"
        unknown = await env.client.post(
            "/api/v1/ppe/test", json={"camera_id": str(uuid.uuid4()), "item_ids": [helmet]}, headers=headers
        )
        assert unknown.status_code == 404
        assert "ppe_test.create" in await _actions(env, "ppe_test.")

    run(migrated_db, scenario)


def test_safety_kit_rule_needs_known_items_and_keeps_them(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        items = (await env.client.get("/api/v1/ppe/items", headers=admin)).json()["data"]
        helmet = items[0]["id"]
        body = {
            "name": "Helmet on the line",
            "measure": "people_missing_ppe",
            "zone_ids": [str(ZONE_KEY)],
            "items": [helmet],
            "compare": "gt",
            "value": 0,
            "for_seconds": 10,
            "severity": "high",
        }
        for bad in ({**body, "items": []}, {**body, "items": [str(uuid.uuid4())]}, {**body, "zone_ids": []}):
            refused = await env.client.post("/api/v1/rules", json=bad, headers=admin)
            assert refused.status_code == 422 and refused.json()["error"], bad
        odd_ones = [{**body, "compare": c, "value": v} for c, v in (("lt", 3), ("gt", 2), ("eq", 1))]
        for odd in odd_ones:
            refused = await env.client.post("/api/v1/rules", json=odd, headers=admin)
            assert refused.status_code == 422 and "anyone is missing" in refused.json()["error"], odd
        made = await env.client.post("/api/v1/rules", json=body, headers=admin)
        assert made.status_code == 201, made.text
        assert made.json()["data"]["items"] == [helmet]
        plain = await env.client.post(
            "/api/v1/rules", json={**body, "measure": "people_in_zone", "name": "Count"}, headers=admin
        )
        assert plain.json()["data"]["items"] == []

    run(fresh_db, scenario)

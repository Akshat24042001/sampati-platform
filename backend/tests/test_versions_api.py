"""Versions (P4-05): See changes, publish with a note, discard, undo as a new number, permissions, audit."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.app.modules.access.permissions import VIEWER
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.rules import service as rules
from backend.app.modules.versions.diff import diff_items
from backend.app.modules.zones import service as zones
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.version_helpers import RULE_KEY, SQUARE, ZONE_KEY, setup_published

URL = "/api/v1/versions"
Items = dict[str, dict[str, Any]]


def test_diff_lists_added_changed_and_removed_with_old_and_new() -> None:
    old: Items = {"a": {"name": "A", "max_people": None}, "b": {"name": "B", "max_people": 2}}
    new: Items = {"a": {"name": "A", "max_people": 0}, "c": {"name": "C", "max_people": 1}}
    found = diff_items("zone", old, new)
    assert [(c.key, c.change) for c in found] == [("a", "changed"), ("c", "added"), ("b", "removed")]
    (field,) = found[0].fields
    assert (field.field, field.old, field.new) == ("max_people", None, 0)
    assert diff_items("rule", old, old) == []


def test_see_changes_then_publish_with_a_note(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, admin = await setup_published(env)
        edit = await env.client.patch(
            f"/api/v1/zones/{ZONE_KEY}", json={"max_people": 0, "min_people": 0}, headers=admin
        )
        assert edit.status_code == 200
        body = {"camera_id": str(camera_id), "name": "Store", "polygon": SQUARE, "min_people": 0}
        assert (await env.client.post("/api/v1/zones", json=body, headers=admin)).status_code == 201
        seen = (await env.client.get(f"{URL}/draft/changes", headers=admin)).json()["data"]
        assert seen["base"] == 1 and seen["draft"] == 2
        kinds = {(c["kind"], c["name"], c["change"]) for c in seen["changes"]}
        assert kinds == {("zone", "Boiler", "changed"), ("zone", "Store", "added")}
        boiler = next(c for c in seen["changes"] if c["name"] == "Boiler")
        assert {"field": "max_people", "old": None, "new": 0} in boiler["fields"]
        pub = await env.client.post(
            f"{URL}/draft/publish", json={"note": " Store is restricted "}, headers=admin
        )
        assert pub.status_code == 200 and pub.json()["data"]["note"] == "Store is restricted"
        listed = (await env.client.get(URL, headers=admin)).json()["data"]
        assert [(v["number"], v["status"], v["in_use"]) for v in listed] == [
            (2, "published", True),
            (1, "published", False),
        ]
        after = (await env.client.get(f"{URL}/draft/changes", headers=admin)).json()["data"]
        assert after == {"base": 2, "draft": None, "changes": []}
        again = await env.client.post(f"{URL}/draft/publish", json={}, headers=admin)
        assert again.status_code == 404

    run(fresh_db, scenario)


def test_discard_drops_the_draft_and_keeps_the_published_version(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        assert (await env.client.delete(f"/api/v1/rules/{RULE_KEY}", headers=admin)).status_code == 200
        assert (await env.client.delete(f"{URL}/draft", headers=admin)).status_code == 200
        assert (await env.client.delete(f"{URL}/draft", headers=admin)).status_code == 404
        async with env.factory() as session:
            site = await site_id(env)
            assert await rules.get_draft(session, site) is None
            live = await rules.latest_published(session, site)
            assert live is not None and live.number == 1
            assert [r.rule_key for r in await rules.list_rules(session, live.id)] == [RULE_KEY]
            actions = set((await session.scalars(select(AuditLog.action))).all())
        assert "version.discard" in actions

    run(fresh_db, scenario)


def test_undo_republishes_an_older_version_as_a_new_number(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        await env.client.patch(f"/api/v1/zones/{ZONE_KEY}", json={"name": "Boiler 2"}, headers=admin)
        await env.client.post(f"{URL}/draft/publish", json={}, headers=admin)
        assert (await env.client.post(f"{URL}/99/restore", json={}, headers=admin)).status_code == 404
        same = await env.client.post(f"{URL}/2/restore", json={}, headers=admin)
        assert same.status_code == 409
        undo = await env.client.post(f"{URL}/1/restore", json={"note": "Back to version 1"}, headers=admin)
        assert undo.status_code == 200 and undo.json()["data"]["number"] == 3
        async with env.factory() as session:
            site = await site_id(env)
            live = await rules.latest_published(session, site)
            assert live is not None and live.number == 3 and live.note == "Back to version 1"
            assert [z.name for z in await zones.list_for_version(session, live.id)] == ["Boiler"]
            kept = await rules.list_rules(session, live.id)
            assert [r.rule_key for r in kept] == [RULE_KEY] and rules.parse_rule(kept[0]).version == 3
            actions = set((await session.scalars(select(AuditLog.action))).all())
        assert {"version.restore", "version.publish"} <= actions
        await env.client.patch(f"/api/v1/zones/{ZONE_KEY}", json={"name": "Boiler 3"}, headers=admin)
        blocked = await env.client.post(f"{URL}/1/restore", json={}, headers=admin)
        assert blocked.status_code == 409 and "draft" in blocked.json()["error"]

    run(fresh_db, scenario)


def test_publish_refuses_a_rule_on_a_removed_zone(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        assert (await env.client.delete(f"/api/v1/zones/{ZONE_KEY}", headers=admin)).status_code == 200
        r = await env.client.post(f"{URL}/draft/publish", json={}, headers=admin)
        assert r.status_code == 409 and "Boiler staffed" in r.json()["error"]

    run(fresh_db, scenario)


def test_viewer_cannot_see_or_publish_versions(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await setup_published(env)
        _, token = await env.login(await env.make_user(VIEWER))
        headers = {"authorization": f"Bearer {token}"}
        assert (await env.client.get(URL, headers=headers)).status_code == 403
        assert (await env.client.post(f"{URL}/draft/publish", json={}, headers=headers)).status_code == 403
        assert (await env.client.post(f"{URL}/1/restore", json={}, headers=headers)).status_code == 403

    run(fresh_db, scenario)

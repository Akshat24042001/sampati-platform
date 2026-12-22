"""Rule edits in the draft (P4-01): create, change, delete, refused values, permissions, audit."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select

from backend.app.modules.access.permissions import SUPERVISOR
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.rules import service as rules
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.version_helpers import RULE_KEY, ZONE_KEY, setup_published

URL = "/api/v1/rules"


def _rule(**over: Any) -> dict[str, Any]:
    return {
        "name": "Store room is out of bounds",
        "measure": "people_in_zone",
        "zone_ids": [str(ZONE_KEY)],
        "compare": "gt",
        "value": 0,
        "for_seconds": 0,
        "severity": "high",
        **over,
    }


def test_create_change_and_delete_go_to_the_draft(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        made = await env.client.post(URL, json=_rule(), headers=admin)
        assert made.status_code == 201, made.text
        key = made.json()["data"]["rule_key"]
        changed = await env.client.put(f"{URL}/{key}", json=_rule(name="Store room", value=1), headers=admin)
        assert changed.status_code == 200 and changed.json()["data"]["value"] == 1
        gone = await env.client.delete(f"{URL}/{RULE_KEY}", headers=admin)
        assert gone.status_code == 200
        shown = (await env.client.get(f"{URL}/edit", headers=admin)).json()["data"]
        assert shown["is_draft"] is True and shown["version"] == 2
        assert [r["name"] for r in shown["rules"]] == ["Store room"]
        published = (await env.client.get(URL, headers=admin)).json()["data"]
        assert [r["rule_key"] for r in published] == [str(RULE_KEY)]
        async with env.factory() as session:
            actions = set(
                (await session.scalars(select(AuditLog.action).where(AuditLog.entity_type == "rule"))).all()
            )
        assert {"rule.create", "rule.update", "rule.delete"} <= actions

    run(fresh_db, scenario)


def test_bad_rules_are_refused_and_nothing_is_saved(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        cases = [
            _rule(measure="helmet_missing"),
            _rule(zone_ids=[]),
            _rule(zone_ids=[str(uuid.uuid4())]),
            _rule(measure="people_still_in_zone", zone_ids=[]),
            _rule(measure="camera_health", zone_ids=[], camera_ids=[str(uuid.uuid4())]),
            _rule(compare="about"),
            _rule(value=-1),
            _rule(for_seconds=-5),
            _rule(severity="huge"),
            _rule(cooldown_seconds=-1),
            _rule(compare="eq", value=0),
            _rule(window={"days": [], "start": "22:00", "end": "06:00"}),
            _rule(window={"days": [0, 0], "start": "22:00", "end": "06:00"}),
            _rule(window={"days": [0], "start": "25:00", "end": "06:00"}),
            _rule(permit="maybe"),
            _rule(measure="camera_health", zone_ids=[], camera_ids=[str(uuid.uuid4())], permit="with"),
        ]
        for body in cases:
            r = await env.client.post(URL, json=body, headers=admin)
            assert r.status_code == 422 and r.json()["error"], body
        missing = await env.client.put(f"{URL}/{uuid.uuid4()}", json=_rule(), headers=admin)
        assert missing.status_code == 404

    run(fresh_db, scenario)


def test_people_not_moving_rule_needs_a_zone_and_keeps_it(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        body = _rule(name="Packing line", measure="people_still_in_zone", for_seconds=5, severity="medium")
        made = await env.client.post(URL, json=body, headers=admin)
        assert made.status_code == 201, made.text
        data = made.json()["data"]
        assert data["measure"] == "people_still_in_zone" and data["zone_ids"] == [str(ZONE_KEY)]
        assert data["for_seconds"] == 5

    run(fresh_db, scenario)


def test_supervisor_cannot_edit_rules(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await setup_published(env)
        _, token = await env.login(await env.make_user(SUPERVISOR))
        headers = {"authorization": f"Bearer {token}"}
        assert (await env.client.post(URL, json=_rule(), headers=headers)).status_code == 403
        assert (await env.client.get(f"{URL}/edit", headers=headers)).status_code == 403
        async with env.factory() as session:
            assert await rules.get_draft(session, await site_id(env)) is None

    run(fresh_db, scenario)


def test_exactly_time_window_and_permit_are_saved(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        window = {"days": [5, 0, 1], "start": "22:00", "end": "06:00"}
        body = _rule(name="Alone at night", compare="eq", value=1, window=window, permit="with")
        made = await env.client.post(URL, json=body, headers=admin)
        assert made.status_code == 201, made.text
        data = made.json()["data"]
        assert data["compare"] == "eq" and data["permit"] == "with"
        assert data["window"] == {"days": [0, 1, 5], "start": "22:00", "end": "06:00"}
        plain = (await env.client.post(URL, json=_rule(name="Plain"), headers=admin)).json()["data"]
        assert plain["window"] is None and plain["permit"] == "any"

    run(fresh_db, scenario)


def test_alert_limits_and_own_stillness_are_optional_and_checked(fresh_db: str) -> None:
    """D45, D46: empty limits stay empty (the settings apply); a rule's own stillness is checked."""

    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        plain = (await env.client.post(URL, json=_rule(name="Plain"), headers=admin)).json()["data"]
        assert plain["cooldown_seconds"] is None and plain["clear_after_seconds"] is None
        assert plain["max_per_hour"] is None and plain["still"] is None
        still = {"window_seconds": 10, "move_limit": 0.03}
        body = _rule(
            name="Desk",
            measure="people_still_in_zone",
            cooldown_seconds=1800,
            clear_after_seconds=120,
            max_per_hour=2,
            still=still,
        )
        made = await env.client.post(URL, json=body, headers=admin)
        assert made.status_code == 201, made.text
        data = made.json()["data"]
        assert (data["cooldown_seconds"], data["clear_after_seconds"], data["max_per_hour"]) == (1800, 120, 2)
        assert data["still"] == still
        refused = [
            _rule(still=still),  # not a not-moving rule
            _rule(measure="people_still_in_zone", still={"window_seconds": 1, "move_limit": 0.05}),
            _rule(measure="people_still_in_zone", still={"window_seconds": 10, "move_limit": 0.5}),
            _rule(max_per_hour=0),
            _rule(clear_after_seconds=-1),
        ]
        for bad in refused:
            r = await env.client.post(URL, json=bad, headers=admin)
            assert r.status_code == 422 and r.json()["error"], bad

    run(fresh_db, scenario)

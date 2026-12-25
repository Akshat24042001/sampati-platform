"""What each rule is doing now, and the on/off switch."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from backend.app.modules.today.rule_states import Now, state_of
from backend.tests.appclient import Env, run
from backend.tests.version_helpers import RULE_KEY, ZONE_KEY, setup_published
from contracts.rules import RuleDef, RuleWindow, zone_limits

KEY = uuid.uuid4()
NOON = datetime(2026, 12, 21, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # a Monday


def _rule(**over: Any) -> RuleDef:
    body: dict[str, Any] = {
        "rule_id": str(KEY),
        "version": 1,
        "name": "r",
        "measure": "people_in_zone",
        "zone_ids": ("z",),
        "compare": "gt",
        "value": 0,
        "for_seconds": 0,
        "severity": "low",
    }
    return RuleDef(**{**body, **over})


def _now(**over: Any) -> Now:
    seen: dict[str, Any] = {
        "local": NOON,
        "permit_zones": set(),
        "alerting": set(),
        "seen_zones": {"z"},
        "seen_cameras": set(),
    }
    return Now(**{**seen, **over})


def test_each_state() -> None:
    night = RuleWindow(days=(0,), start="22:00", end="06:00")
    assert state_of(KEY, _rule(), _now()) == "watching"
    assert state_of(KEY, _rule(), _now(alerting={KEY})) == "alerting"
    assert state_of(KEY, _rule(enabled=False), _now(alerting={KEY})) == "off"
    assert state_of(KEY, _rule(window=night), _now()) == "outside_hours"
    assert state_of(KEY, _rule(permit="without"), _now(permit_zones={"z"})) == "permit_open"
    assert state_of(KEY, _rule(permit="with"), _now()) == "no_permit"


def test_a_camera_that_cannot_be_seen_is_never_watching() -> None:
    assert state_of(KEY, _rule(), _now(seen_zones=set())) == "cannot_see"


def test_a_switched_off_rule_gives_its_zone_no_limits() -> None:
    assert zone_limits("z", [_rule()]) == (0, 0)
    assert zone_limits("z", [_rule(enabled=False)]) == (0, None)


def test_switching_off_survives_an_edit_and_shows_in_the_changes(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        url = f"/api/v1/rules/{RULE_KEY}"
        off = await env.client.put(f"{url}/enabled", json={"enabled": False}, headers=admin)
        assert off.status_code == 200, off.text
        assert off.json()["data"]["enabled"] is False
        edit = {
            "name": "Renamed",
            "measure": "people_in_zone",
            "zone_ids": [str(ZONE_KEY)],
            "compare": "gt",
            "value": 0,
            "for_seconds": 0,
            "severity": "high",
        }
        kept = await env.client.put(url, json=edit, headers=admin)
        assert kept.json()["data"]["enabled"] is False
        changes = (await env.client.get("/api/v1/versions/draft/changes", headers=admin)).json()["data"]
        fields = {f["field"]: (f.get("old"), f.get("new")) for f in changes["changes"][0]["fields"]}
        assert fields["enabled"] == (True, False)
        states = await env.client.get("/api/v1/today/rules", headers=admin)
        assert states.status_code == 200
        assert [s["state"] for s in states.json()["data"]] in (["cannot_see"], ["outside_hours"])

    run(fresh_db, scenario)

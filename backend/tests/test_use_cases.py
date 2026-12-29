"""Use cases are what is sold and switched (D73), including attempts to run one that was not sold."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import text

from backend.app.modules.cameras import service as cameras
from backend.app.modules.features import catalog
from backend.app.modules.features import service as features
from backend.app.modules.rules.schemas import ZONE_MEASURES
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.use_cases import starter
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.test_provider import Codes, P, body, person, provider, set_up
from contracts.features import Grant, grants_of, may_run

FULL = dict(catalog.PLANS["full"])
SQUARE = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1}, {"x": 0.9, "y": 0.9}]
Head = dict[str, str]


class Site:
    """A site with an Owner, Aivaura's login, two cameras with a zone each, and the full plan."""

    def __init__(self, env: Env, owner: Head, aivaura: Head, codes: Codes) -> None:
        self.env, self.owner, self.aivaura, self.codes = env, owner, aivaura, codes
        self.zones: list[str] = []
        self.ids: dict[str, str] = {}

    async def sell(self, sold: Mapping[str, int | None], **more: Any) -> Any:
        payload = body("full", {**FULL, **more.pop("levels", {})})
        payload |= {"use_cases": {self.ids.get(k, k): n for k, n in sold.items()}, **more}
        return await self.env.client.put(f"{P}/features", json=payload, headers=self.aivaura)

    async def add(self, sold: str | None, head: Head | None = None, zone: int = 0, **change: Any) -> Any:
        rule: dict[str, Any] = {"name": "A rule", "zone_ids": [self.zones[zone]]}
        rule |= {
            "measure": "people_in_zone",
            "compare": "lt",
            "value": 1,
            "for_seconds": 60,
            "severity": "low",
        }
        rule |= {"use_case_id": self.ids.get(sold, sold) if sold else None, **change}
        return await self.env.client.post("/api/v1/rules", json=rule, headers=head or self.owner)

    async def names(self, head: Head) -> list[str]:
        rows = (await self.env.client.get("/api/v1/rules/edit", headers=head)).json()["data"]["rules"]
        return [r["name"] for r in rows]


async def open_site(env: Env) -> Site:
    codes = await set_up(env)
    site = Site(env, await person(env), await provider(env, codes), codes)
    for row in (await env.client.get(f"{P}/use-cases", headers=site.aivaura)).json()["data"]:
        site.ids[row["name"]] = row["id"]
    r = await env.client.put(f"{P}/features", json=body("full", FULL), headers=site.aivaura)
    assert r.status_code == 200, r.text
    place = await site_id(env)
    async with env.factory() as session:
        made = [
            await cameras.create_file_camera(session, place, f"Cam {n}", f"c{n}.mp4", actor_label="test")
            for n in range(2)
        ]
        await session.commit()
        ids = [str(camera.id) for camera in made]
    for n, camera_id in enumerate(ids):
        zone = {"name": f"Zone {n}", "camera_id": camera_id, "polygon": SQUARE}
        added = await env.client.post("/api/v1/zones", json=zone, headers=site.owner)
        assert added.status_code == 201, added.text
        site.zones.append(added.json()["data"]["id"])
    return site


def test_starters_are_good_data() -> None:
    rows = starter.rows()
    assert len({r["id"] for r in rows}) == len({r["name"].lower() for r in rows}) == len(rows)
    for r in rows:
        assert r["measure"] in ZONE_MEASURES and r["packs"], r["name"]
        assert len(r["name"]) <= 100 and len(r["help"]) <= 300
        assert not r["value_open"] or r["value"] >= 1, r["name"]


def test_what_may_run() -> None:
    grants = {"a": Grant("people_in_zone", "lt", 1.0), "b": Grant("people_in_zone", "gt", None)}
    assert may_run(None, "x", "people_in_zone", "gt", 0)  # not sold by use case
    assert may_run(grants, None, "people_in_zone", "gt", 0)  # from before use cases
    assert may_run(grants, "a", "people_in_zone", "lt", 1)
    assert not may_run(grants, "a", "people_in_zone", "gt", 0)
    assert not may_run(grants, "a", "vehicles_in_zone", "lt", 1)
    assert not may_run(grants, "x", "people_in_zone", "lt", 1)
    assert may_run(grants, "b", "people_in_zone", "gt", 7)
    assert not may_run(grants, "b", "people_in_zone", "gt", 0)  # "too many" cannot become "nobody"
    assert grants_of({"levels": {}}) is None and grants_of(None) is None
    assert grants_of({"use_cases": {}}) == {}


def test_a_client_makes_only_what_was_sold(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        assert (await site.sell({"Counter empty": None, "Queue too long": None})).status_code == 200
        offered = (await env.client.get("/api/v1/rules/use-cases", headers=site.owner)).json()["data"]
        assert offered["only_these"] is True
        assert [u["name"] for u in offered["use_cases"]] == ["Counter empty", "Queue too long"]
        assert "price" not in json.dumps(offered)

        assert (await site.add(None)).json()["error"] == use_cases.PICK_ONE
        assert (await site.add("Night entry")).json()["error"] == use_cases.NOT_GIVEN
        assert (await site.add(str(uuid.uuid4()))).status_code == 422
        turned = await site.add("Counter empty", compare="gt", value=0)
        assert (turned.status_code, turned.json()["error"]) == (422, use_cases.MEANING)
        assert (await site.add("Counter empty", measure="vehicles_in_zone")).status_code == 422
        assert (await site.add("Queue too long", compare="gt", value=0)).status_code == 422
        assert (await site.add("Queue too long", compare="gt", value=8)).status_code == 201

        made = await site.add("Counter empty")
        assert made.status_code == 201, made.text
        rule = made.json()["data"]
        url = f"/api/v1/rules/{rule['rule_key']}"
        ok = {**rule, "for_seconds": 600, "severity": "high"}
        assert (await env.client.put(url, json=ok, headers=site.owner)).status_code == 200
        for change in (
            {"compare": "gt", "value": 0},
            {"use_case_id": None},
            {"use_case_id": site.ids["Night entry"]},
        ):
            r = await env.client.put(url, json={**rule, **change}, headers=site.owner)
            assert r.status_code == 422, change

    run(fresh_db, scenario)


def test_aivaura_can_make_any_rule_and_old_rules_go_on(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        assert (await site.sell({})).status_code == 200
        own = await site.add(None, site.aivaura, compare="gt", value=0)
        assert own.status_code == 201, own.text
        rule = own.json()["data"]
        assert await site.names(site.owner) == ["A rule"]
        url = f"/api/v1/rules/{rule['rule_key']}"
        longer = await env.client.put(url, json={**rule, "for_seconds": 5}, headers=site.owner)
        assert longer.status_code == 200, longer.text
        other = await env.client.put(url, json={**rule, "value": 9}, headers=site.owner)
        assert other.status_code == 422

    run(fresh_db, scenario)


def test_camera_numbers_hold(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        assert (await site.sell({"Counter empty": 1})).status_code == 200
        first = await site.add("Counter empty")
        assert first.status_code == 201
        assert (await site.add("Counter empty")).status_code == 201  # the same camera again
        full = await site.add("Counter empty", zone=1)
        assert (full.status_code, full.json()["error"]) == (409, use_cases.CAMERAS_FULL)
        rule = first.json()["data"]
        url = f"/api/v1/rules/{rule['rule_key']}"
        moved = await env.client.put(url, json={**rule, "zone_ids": [site.zones[1]]}, headers=site.owner)
        assert moved.status_code == 409
        # Switched off it takes no camera, and switching it on again is checked.
        assert (await site.add("Counter empty", zone=1, enabled=False)).status_code == 201
        off = [
            r
            for r in (await env.client.get("/api/v1/rules/edit", headers=site.owner)).json()["data"]["rules"]
            if not r["enabled"]
        ]
        on = await env.client.put(
            f"/api/v1/rules/{off[0]['rule_key']}/enabled", json={"enabled": True}, headers=site.owner
        )
        assert on.status_code == 409
        used = (await env.client.get("/api/v1/rules/use-cases", headers=site.owner)).json()["data"][
            "use_cases"
        ]
        assert (used[0]["cameras"], used[0]["cameras_used"]) == (1, 1)

    run(fresh_db, scenario)


def test_taking_one_away_stops_it_and_giving_it_back_restores_it(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        await site.sell({"Counter empty": None})
        assert (await site.add("Counter empty")).status_code == 201
        done = await env.client.post("/api/v1/versions/draft/publish", json={"note": ""}, headers=site.owner)
        assert done.status_code == 200, done.text

        async def states() -> int:
            return len((await env.client.get("/api/v1/today/rules", headers=site.owner)).json()["data"])

        assert await states() == 1
        await site.sell({})
        assert await states() == 0
        assert await site.names(site.owner) == []
        seen = (await env.client.get("/api/v1/rules/edit", headers=site.aivaura)).json()["data"]["rules"]
        assert [r["given"] for r in seen] == [False]
        await site.sell({"Counter empty": None})
        assert await states() == 1

    run(fresh_db, scenario)


def test_tabs_are_gone_from_the_api_too(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        r = await site.sell({}, hidden_tabs=["rules", "users", "changes", "made up"])
        assert r.status_code == 200, r.text
        me = (await env.client.get("/api/v1/auth/me", headers=site.owner)).json()["data"]
        assert me["hidden_tabs"] == ["changes", "rules", "users"]
        assert not {"rules.manage", "users.manage", "audit.view"} & set(me["permissions"])
        for path in ("/users", "/audit", "/rules/edit"):
            assert (await env.client.get(f"/api/v1{path}", headers=site.owner)).status_code == 404, path
        mine = (await env.client.get("/api/v1/auth/me", headers=site.aivaura)).json()["data"]
        assert mine["hidden_tabs"] == [] and "rules.manage" in mine["permissions"]
        # Saving without the two new parts keeps them, and so does a new password.
        kept = await env.client.put(f"{P}/features", json=body("full", FULL), headers=site.aivaura)
        assert kept.status_code == 200
        async with env.factory() as session:
            now = await features.granted(session)
            assert now.use_cases == {} and now.hidden_tabs == {"changes", "rules", "users"}

    run(fresh_db, scenario)


def test_library_changes_and_private_prices(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        new = {"name": "Table waiting", "help": "x", "measure": "people_in_zone", "compare": "gt", "value": 0}
        new |= {
            "for_seconds": 600,
            "severity": "low",
            "packs": ["Restaurant", "Restaurant", " "],
            "price": 73519,
        }
        url = f"{P}/use-cases"
        made = await env.client.post(url, json=new, headers=site.aivaura)
        assert made.status_code == 201, made.text
        again = await env.client.post(url, json={**new, "name": "table WAITING"}, headers=site.aivaura)
        assert again.status_code == 409
        for bad in ({"measure": "camera_health"}, {"value_open": True}, {"compare": "eq"}):
            r = await env.client.post(url, json={**new, "name": "Other", **bad}, headers=site.aivaura)
            assert r.status_code == 422, bad
        key = made.json()["data"]["id"]
        edit = {
            **new,
            "name": "Guest waiting",
            "price": 73520,
            "compare": "lt",
        }  # the meaning is not taken over
        assert (await env.client.put(f"{url}/{key}", json=edit, headers=site.aivaura)).status_code == 200
        rows = (await env.client.get(url, headers=site.aivaura)).json()["data"]
        row = next(r for r in rows if r["id"] == key)
        assert (row["name"], row["price"], row["compare"], row["packs"]) == (
            "Guest waiting",
            73520,
            "gt",
            ["Restaurant"],
        )
        for method, path, payload in (("GET", "", None), ("POST", "", new), ("PUT", f"/{key}", edit)):
            r = await env.client.request(method, url + path, json=payload, headers=site.owner)
            assert r.status_code == 404
        async with env.factory() as session:
            logged = await session.scalars(text("SELECT coalesce(new_value::text, '') FROM audit_log"))
            assert not any("7351" in line or "73520" in line for line in logged)
            stored = await session.scalar(text("SELECT price FROM use_cases WHERE price IS NOT NULL"))
            assert b"73520" not in bytes(stored)
        shown = (await env.client.get("/api/v1/audit", headers=site.owner)).text
        assert "Guest waiting" not in shown

    run(fresh_db, scenario)


def test_kit_use_case_needs_the_kit_feature(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        kit = {"Helmet, vest or other kit missing": None}
        r = await site.sell(kit, levels={"ppe": "off"})
        assert (r.status_code, r.json()["error"]) == (422, use_cases.KIT_OFF)
        assert (await site.sell(kit)).status_code == 200
        assert (await site.sell({str(uuid.uuid4()): None})).status_code == 404

    run(fresh_db, scenario)


def test_a_new_site_starts_with_no_use_case(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        async with env.factory() as session:
            assert (await features.granted(session)).use_cases == {}

    run(fresh_db, scenario)


def test_a_long_list_fits(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        assert (await site.sell(dict.fromkeys(site.ids, 3))).status_code == 200
        async with env.factory() as session:
            assert len((await features.granted(session)).use_cases or {}) == len(starter.LINES)
            assert (
                int(await session.scalar(text("SELECT max(length(body)) FROM site_feature_sets")) or 0) > 4000
            )

    run(fresh_db, scenario)

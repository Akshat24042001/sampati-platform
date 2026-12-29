"""Features and cameras per person (D69), tried the way someone would try to get around them: by calling
the API directly. Hiding a button is not a limit."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute

from backend.app.main import create_app
from backend.app.modules.access.deps import current_principal
from backend.app.modules.features import catalog
from backend.app.modules.settings.client import CLIENT_KEYS
from backend.tests.appclient import PASSWORD, Env, run, run_http
from backend.tests.incident_helpers import site_id
from backend.tests.test_provider import P, body, person, provider, set_up

A = "/api/v1"
# No sign in needed, or checked inside the route because a browser cannot send headers there.
OPEN_OR_OWN_CHECK = {
    "/health",
    "/auth/login",
    "/auth/refresh",
    "/auth/logout",
    "/provider/login",
    "/settings/public/language",
    "/live",
    "/cameras/{camera_id}/detection",
    "/cameras/{camera_id}/detection/status",
    "/cameras/{camera_id}/detection/stream",
}


def _guarded(dependant: Any) -> bool:
    return any(
        d.call is current_principal or getattr(d.call, "__name__", "") == "provider_only" or _guarded(d)
        for d in dependant.dependencies
    )


def _routes(app: Any) -> list[APIRoute]:
    found: list[APIRoute] = []
    for route in app.routes:
        inner = getattr(route, "original_router", None)
        found += [route] if isinstance(route, APIRoute) else _routes(inner) if inner else []
    return found


def test_every_route_checks_who_is_asking() -> None:
    routes = _routes(create_app())
    assert len(routes) > 50
    bare = {r.path.removeprefix(A) for r in routes if not _guarded(r.dependant)}
    assert bare == OPEN_OR_OWN_CHECK


def test_no_list_of_addresses_is_open(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        for path in ("/openapi.json", "/docs", "/redoc"):
            reply = await env.client.get(path)
            assert reply.status_code == 404 or "paths" not in reply.text

    run(fresh_db, scenario)


async def two_cameras(env: Env, head: dict[str, str]) -> tuple[str, str]:
    await site_id(env)
    ids = []
    for number in (1, 2):
        new = {
            "name": f"Camera {number}",
            "host": f"192.0.2.{number}",
            "sub_path": "/made-up-path",
            "username": "viewer",
            "password": "made-up",
            "privacy_confirmed": True,
        }
        reply = await env.client.post(f"{A}/cameras", json=new, headers=head)
        assert reply.status_code == 201, reply.text
        ids.append(reply.json()["data"]["id"])
    return ids[0], ids[1]


async def give(env: Env, head: dict[str, str], levels: dict[str, Any], **limits: Any) -> None:
    reply = await env.client.put(f"{P}/features", json=body("custom", levels, **limits), headers=head)
    assert reply.status_code == 200, reply.text


async def user_id(env: Env, head: dict[str, str], role: str) -> str:
    rows = (await env.client.get(f"{A}/users", headers=head)).json()["data"]
    return str(next(r["id"] for r in rows if r["role"] == role))


OFF_CALLS = [
    ("reports", "GET", "/insights?from=2026-12-01&to=2026-12-02"),
    ("permits", "GET", "/permits"),
    ("ppe", "GET", "/ppe/items"),
    ("training", "GET", "/training/pictures"),
    ("cameras", "POST", "/cameras/find"),
    ("zones", "DELETE", f"/zones/{uuid.uuid4()}"),
    ("rules", "DELETE", f"/rules/{uuid.uuid4()}"),
    ("detection", "GET", f"/cameras/{uuid.uuid4()}/detection/status"),
]


@pytest.mark.parametrize("who", ["Owner", "Admin", "Supervisor", "Viewer"])
def test_a_feature_that_is_off_is_gone_for_everyone(fresh_db: str, who: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        await give(env, await provider(env, codes), dict(catalog.CORE))
        head = await person(env, who)
        for feature, method, path in OFF_CALLS:
            reply = await env.client.request(method, A + path, headers=head)
            # 404 where the role would have it, 403 where the role never does. Never an answer.
            assert reply.status_code in (403, 404), (feature, reply.status_code)
            if who == "Owner":
                assert reply.status_code == 404, feature
        for path in ("/zones/states", "/incidents", "/cameras", "/rules"):  # the core goes on
            assert (await env.client.get(A + path, headers=head)).status_code == 200, path

    run(fresh_db, scenario)


def test_the_new_normal_view_button(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        aivaura = await provider(env, codes)
        await give(env, aivaura, dict(catalog.PLANS["full"]))
        camera, _ = await two_cameras(env, aivaura)
        url = f"{A}/cameras/{camera}/normal-view"
        assert (await env.client.post(url, headers=await person(env, "Viewer"))).status_code == 403
        assert (await env.client.post(url, headers=await person(env))).status_code == 200
        kept = await env.client.get(
            f"{A}/settings/health.learn_view_from?camera_id={camera}", headers=aivaura
        )
        assert kept.json()["data"]["value"] > 1_700_000_000
        listed = {s["key"] for s in (await env.client.get(f"{A}/settings", headers=aivaura)).json()["data"]}
        assert "health.learn_view_from" not in listed
        await give(env, aivaura, {**catalog.PLANS["full"], "blocked": "off"})
        assert (await env.client.post(url, headers=await person(env))).status_code == 404

    run(fresh_db, scenario)


def test_client_sees_plain_settings_only(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        aivaura = await provider(env, codes)
        await give(env, aivaura, dict(catalog.PLANS["full"]))
        head = await person(env)
        shown = {s["key"] for s in (await env.client.get(f"{A}/settings", headers=head)).json()["data"]}
        assert shown == set(CLIENT_KEYS)
        for key in ("detect.min_confidence", "access.lockout_attempts", "camera.read_timeout_seconds"):
            url = f"{A}/settings/{key}"
            assert (await env.client.get(url, headers=head)).status_code == 404
            put = {"level": "site", "value": 0.5}
            assert (await env.client.put(url, json=put, headers=head)).status_code == 404
            gone = await env.client.request("DELETE", f"{url}?level=site", headers=head)
            assert gone.status_code == 404
            assert (await env.client.get(url, headers=aivaura)).status_code == 200

    run(fresh_db, scenario)


def test_camera_address_and_plan_changes_stay_with_aivaura(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        aivaura = await provider(env, codes)
        await two_cameras(env, aivaura)
        head = await person(env)
        for path in ("/cameras", "/logs/audit?page_size=100"):
            text = (await env.client.get(A + path, headers=head)).text
            for secret in ("192.0.2.", "made-up", "viewer"):
                assert secret not in text, (path, secret)
        log = (await env.client.get(f"{A}/logs/audit?page_size=100", headers=head)).json()["data"]["items"]
        actions = {row["action"] for row in log}
        assert not any(a.startswith("provider.") for a in actions)
        assert "auth.login" in actions  # the sign in itself is shown: the login is not a secret
        assert "192.0.2.1" in (await env.client.get(f"{A}/cameras", headers=aivaura)).text

    run(fresh_db, scenario)


def test_camera_limit_of_the_plan(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        aivaura = await provider(env, codes)
        await give(env, aivaura, dict(catalog.PLANS["full"]), cameras=2)
        await two_cameras(env, aivaura)
        new = {
            "name": "Three",
            "host": "192.0.2.3",
            "username": "v",
            "password": "x",
            "privacy_confirmed": True,
        }
        assert (await env.client.post(f"{A}/cameras", json=new, headers=aivaura)).status_code == 409

    run(fresh_db, scenario)


async def _limited(
    env: Env, cams: list[str], role: str = "Supervisor"
) -> tuple[dict[str, str], dict[str, str]]:
    owner, held = await person(env), await person(env, role)
    url = f"{A}/users/{await user_id(env, owner, role)}"
    reply = await env.client.patch(url, json={"camera_ids": cams}, headers=owner)
    assert reply.status_code == 200, reply.text
    return owner, held


def test_a_person_held_to_one_camera(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        owner = await person(env)
        first, second = await two_cameras(env, owner)
        zone = {
            "name": "Gate",
            "camera_id": second,
            "polygon": [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}],
        }
        made = await env.client.post(f"{A}/zones", json=zone, headers=owner)
        assert made.status_code == 201, made.text
        assert (
            await env.client.post(f"{A}/versions/draft/publish", json={}, headers=owner)
        ).status_code == 200
        _, held = await _limited(env, [first])
        names = [c["name"] for c in (await env.client.get(f"{A}/cameras", headers=held)).json()["data"]]
        assert names == ["Camera 1"]
        assert (await env.client.get(f"{A}/cameras/{second}", headers=held)).status_code == 404
        assert (await env.client.get(f"{A}/cameras/{second}/picture", headers=held)).status_code == 404
        assert (await env.client.get(f"{A}/zones?camera_id={second}", headers=held)).status_code == 404
        assert (await env.client.get(f"{A}/zones/feet?camera_id={second}", headers=held)).status_code == 404
        assert (await env.client.get(f"{A}/zones/states", headers=held)).json()["data"]["zones"] == []
        seen = (await env.client.get(f"{A}/today/cameras", headers=held)).json()["data"]["cameras"]
        assert [c["camera_id"] for c in seen] == [first]
        days = "/insights?from=2026-12-01&to=2026-12-02"
        report = (await env.client.get(A + days, headers=held)).text
        assert "Gate" not in report and "Camera 2" not in report
        assert "Gate" in (await env.client.get(A + days, headers=owner)).text

    run(fresh_db, scenario)


def test_live_video_of_a_hidden_camera_is_refused(fresh_db: str) -> None:
    from websockets.asyncio.client import connect
    from websockets.exceptions import InvalidStatus

    async def scenario(env: Env) -> None:
        owner = await person(env)
        first, second = await two_cameras(env, owner)
        _, held = await _limited(env, [first])
        base = str(env.client.base_url).replace("http", "ws")
        token = held["Authorization"].split()[1]
        with pytest.raises(InvalidStatus, match="403"):
            async with connect(f"{base}{A}/cameras/{second}/live?token={token}"):
                pass

    run_http(fresh_db, scenario)


def test_admin_only_takes_away_and_not_from_themself(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        await give(env, await provider(env, codes), {**catalog.PLANS["basic"], "permits": "view"})
        owner, admin = await person(env), await person(env, "Admin")
        supervisor = await person(env, "Supervisor")
        admin_url = f"{A}/users/{await user_id(env, owner, 'Admin')}"
        held_url = f"{A}/users/{await user_id(env, owner, 'Supervisor')}"
        choices = (await env.client.get(f"{A}/users/choices", headers=owner)).json()["data"]
        offered = {c["name"]: c["levels"] for c in choices["features"]["Supervisor"]}
        assert offered == {"reports": ["off", "view"], "permits": ["off", "view"]}

        async def patch(url: str, head: dict[str, str], change: dict[str, Any]) -> int:
            return (await env.client.patch(url, json=change, headers=head)).status_code

        assert await patch(admin_url, admin, {"features": {"reports": "off"}}) == 409
        assert await patch(held_url, admin, {"features": {"ppe": "edit"}}) == 422
        assert await patch(held_url, admin, {"features": {"permits": "edit"}}) == 422
        assert await patch(admin_url, owner, {"camera_ids": []}) == 422
        assert await patch(held_url, supervisor, {"features": None}) == 403
        assert await patch(held_url, admin, {"features": {"reports": "off"}}) == 200
        days = "/insights?from=2026-12-01&to=2026-12-02"
        assert (await env.client.get(A + days, headers=supervisor)).status_code == 404
        assert (await env.client.get(A + days, headers=admin)).status_code == 200
        assert await patch(held_url, admin, {"features": None}) == 200
        assert (await env.client.get(A + days, headers=supervisor)).status_code == 200

    run(fresh_db, scenario)


def test_switching_a_person_off_ends_everything_at_once(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        owner, viewer = await person(env), await person(env, "Viewer")
        url = f"{A}/users/{await user_id(env, owner, 'Viewer')}"
        assert (await env.client.patch(url, json={"is_active": False}, headers=owner)).status_code == 200
        assert (await env.client.get(f"{A}/incidents", headers=viewer)).status_code == 401
        new = {"username": "late", "password": PASSWORD, "role": "Viewer", "camera_ids": []}
        made = await env.client.post(f"{A}/users", json=new, headers=owner)
        assert made.status_code == 201 and made.json()["data"]["camera_ids"] == []

    run(fresh_db, scenario)

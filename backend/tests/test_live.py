"""The live channel: a client gets a new incident within 2 seconds of its insert (R35)."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

from backend.app.core.site_models import Site
from backend.app.modules.access.permissions import SUPERVISOR, SUPPORT
from backend.tests.appclient import Env, run, run_http
from backend.tests.incident_helpers import incident_values, insert_incident, site_id

WITHIN_SECONDS = 2.0


async def _next_event(lines: AsyncIterator[str]) -> tuple[str, dict[str, str]]:
    name = ""
    async for line in lines:
        if line.startswith("event: "):
            name = line[len("event: ") :]
        elif line.startswith("data: "):
            return name, json.loads(line[len("data: ") :])
    raise AssertionError("stream ended")


def test_new_incident_arrives_within_two_seconds(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        _, token = await env.login(await env.make_user(SUPERVISOR))
        async with env.client.stream("GET", "/api/v1/live", params={"token": token}) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            lines = response.aiter_lines()
            assert await anext(lines) == ": connected"
            started = time.monotonic()
            created = await insert_incident(migrated_db, incident_values(site))
            name, data = await _next_event(lines)
            assert time.monotonic() - started < WITHIN_SECONDS
            assert name == "incident"
            assert data["id"] == str(created)
            assert data["site_id"] == str(site)

    run_http(migrated_db, scenario)


def test_only_own_site_events_are_sent_and_header_auth_works(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        async with env.factory() as session:
            other = Site(name="Other site")
            session.add(other)
            await session.commit()
        _, token = await env.login(await env.make_user(SUPERVISOR))
        headers = {"authorization": f"Bearer {token}"}
        async with env.client.stream("GET", "/api/v1/live", headers=headers) as response:
            lines = response.aiter_lines()
            assert await anext(lines) == ": connected"
            await insert_incident(migrated_db, incident_values(other.id))
            mine = await insert_incident(migrated_db, incident_values(site))
            name, data = await _next_event(lines)
            assert (name, data["id"]) == ("incident", str(mine))

    run_http(migrated_db, scenario)


def test_bad_token_is_refused(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        r = await env.client.get("/api/v1/live", params={"token": "nonsense"})
        assert r.status_code == 401
        assert r.json()["data"] is None
        r = await env.client.get("/api/v1/live")
        assert r.status_code == 401

    run(migrated_db, scenario)


def test_live_needs_incidents_view(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, token = await env.login(await env.make_user(SUPPORT))
        r = await env.client.get("/api/v1/live", params={"token": token})
        assert r.status_code == 403
        r = await env.client.get("/api/v1/live", headers={"authorization": f"Bearer {token}"})
        assert r.status_code == 403

    run(migrated_db, scenario)

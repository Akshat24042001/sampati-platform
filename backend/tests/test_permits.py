"""Permits to work (D43): open, one per zone, close, expiry, audit, envelope and permissions."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from backend.app.core.security import utcnow
from backend.app.modules.access.permissions import SUPERVISOR
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.permits.models import Permit
from backend.tests.appclient import Env, run
from backend.tests.version_helpers import ZONE_KEY, setup_published

URL = "/api/v1/permits"


def _body(hours: float = 2, zone: uuid.UUID = ZONE_KEY, work: str = "Welding on tank 2") -> dict[str, Any]:
    return {
        "zone_key": str(zone),
        "work": work,
        "valid_until": (utcnow() + timedelta(hours=hours)).isoformat(),
    }


async def _actions(env: Env) -> list[str]:
    async with env.factory() as session:
        return list(await session.scalars(select(AuditLog.action).where(AuditLog.entity_type == "permit")))


def test_open_one_per_zone_close_and_audit(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        made = await env.client.post(URL, json=_body(), headers=admin)
        assert made.status_code == 201, made.text
        permit = made.json()["data"]
        assert made.json()["error"] is None
        assert permit["status"] == "open" and permit["zone_name"] == "Boiler"
        assert permit["issued_by"].startswith("admin-")
        twin = await env.client.post(URL, json=_body(), headers=admin)
        assert twin.status_code == 409 and twin.json()["data"] is None
        assert "already has an open permit" in twin.json()["error"]
        shut = await env.client.post(f"{URL}/{permit['id']}/close", json={"note": "done"}, headers=admin)
        assert shut.status_code == 200 and shut.json()["data"]["status"] == "closed"
        assert shut.json()["data"]["close_note"] == "done"
        again = await env.client.post(f"{URL}/{permit['id']}/close", json={}, headers=admin)
        assert again.status_code == 409
        reopened = await env.client.post(URL, json=_body(), headers=admin)
        assert reopened.status_code == 201
        listed = (await env.client.get(URL, headers=admin)).json()["data"]
        assert [p["status"] for p in listed] == ["open", "closed"]
        only_open = (await env.client.get(f"{URL}?open=true", headers=admin)).json()["data"]
        assert [p["id"] for p in only_open] == [reopened.json()["data"]["id"]]
        assert sorted(await _actions(env)) == ["permit.close", "permit.open", "permit.open"]

    run(fresh_db, scenario)


def test_expired_permit_is_not_open_and_frees_the_zone(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        made = (await env.client.post(URL, json=_body(), headers=admin)).json()["data"]
        async with env.factory() as session:
            past = utcnow() - timedelta(minutes=1)
            await session.execute(
                update(Permit).where(Permit.id == uuid.UUID(made["id"])).values(valid_until=past)
            )
            await session.commit()
        listed = (await env.client.get(URL, headers=admin)).json()["data"]
        assert [p["status"] for p in listed] == ["expired"]
        assert (await env.client.get(f"{URL}?open=true", headers=admin)).json()["data"] == []
        assert (await env.client.post(f"{URL}/{made['id']}/close", json={}, headers=admin)).status_code == 409
        assert (await env.client.post(URL, json=_body(), headers=admin)).status_code == 201

    run(fresh_db, scenario)


def test_refused_values(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        too_long = await env.client.post(URL, json=_body(hours=9), headers=admin)
        assert too_long.status_code == 422 and "at most 8 hours" in too_long.json()["error"]
        past = await env.client.post(URL, json=_body(hours=-1), headers=admin)
        assert past.status_code == 422
        empty = await env.client.post(URL, json=_body(work="   "), headers=admin)
        assert empty.status_code == 422
        nowhere = await env.client.post(URL, json=_body(zone=uuid.uuid4()), headers=admin)
        assert nowhere.status_code == 404
        missing = await env.client.post(f"{URL}/{uuid.uuid4()}/close", json={}, headers=admin)
        assert missing.status_code == 404
        assert await _actions(env) == []

    run(fresh_db, scenario)


def test_any_signed_in_user_reads_only_zone_managers_change(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, admin = await setup_published(env)
        made = (await env.client.post(URL, json=_body(), headers=admin)).json()["data"]
        _, token = await env.login(await env.make_user(SUPERVISOR))
        sup = {"authorization": f"Bearer {token}"}
        read = await env.client.get(URL, headers=sup)
        assert read.status_code == 200 and len(read.json()["data"]) == 1
        assert (await env.client.post(URL, json=_body(), headers=sup)).status_code == 403
        assert (await env.client.post(f"{URL}/{made['id']}/close", json={}, headers=sup)).status_code == 403
        assert (await env.client.get(URL)).status_code == 401

    run(fresh_db, scenario)

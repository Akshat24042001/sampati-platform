"""Incidents API: filters, acknowledge, resolve, mark, idempotency keys, permissions, audit."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from backend.app.modules.access.permissions import ADMIN, SUPERVISOR, VIEWER
from backend.app.modules.logs.models import AuditLog
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id
from backend.tests.version_helpers import RULE_KEY, ZONE_KEY, setup_published

URL = "/api/v1/incidents"


async def _headers(env: Env, role: str) -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return {"authorization": f"Bearer {token}"}


async def _make(env: Env, db: str, **over: object) -> uuid.UUID:
    created = await insert_incident(db, incident_values(await site_id(env), **over))
    assert created is not None
    return created


async def _audit_count(env: Env, incident: uuid.UUID, action: str) -> int:
    async with env.factory() as session:
        query = select(func.count()).select_from(AuditLog)
        query = query.where(AuditLog.entity_id == str(incident), AuditLog.action == action)
        return (await session.scalar(query)) or 0


def test_list_get_and_filters(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        head = await _headers(env, VIEWER)
        subject = uuid.uuid4()
        old = datetime.now(UTC) - timedelta(days=3)
        low = await _make(env, migrated_db, subject_id=subject, severity="low", opened_at=old)
        high = await _make(env, migrated_db, subject_id=subject, severity="high")
        r = await env.client.get(URL, params={"subject_id": str(subject)}, headers=head)
        body = r.json()
        assert r.status_code == 200 and body["error"] is None
        assert body["data"]["total"] == 2
        assert [i["id"] for i in body["data"]["items"]] == [str(high), str(low)]
        r = await env.client.get(URL, params={"subject_id": str(subject), "severity": "low"}, headers=head)
        assert [i["id"] for i in r.json()["data"]["items"]] == [str(low)]
        since = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        r = await env.client.get(URL, params={"subject_id": str(subject), "date_from": since}, headers=head)
        assert [i["id"] for i in r.json()["data"]["items"]] == [str(high)]
        r = await env.client.get(
            URL, params={"subject_id": str(subject), "page_size": 1, "page": 2}, headers=head
        )
        assert r.json()["data"]["total"] == 2 and len(r.json()["data"]["items"]) == 1
        r = await env.client.get(URL, params={"status": "resolved", "subject_id": str(subject)}, headers=head)
        assert r.json()["data"]["total"] == 0
        r = await env.client.get(f"{URL}/{high}", headers=head)
        assert r.json()["data"]["id"] == str(high) and "idempotency_key" not in r.json()["data"]
        assert (await env.client.get(f"{URL}/{uuid.uuid4()}", headers=head)).status_code == 404

    run(migrated_db, scenario)


def test_permissions(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        incident = await _make(env, migrated_db)
        assert (await env.client.get(URL)).status_code == 401
        viewer = await _headers(env, VIEWER)
        assert (await env.client.get(URL, headers=viewer)).status_code == 200
        for action in ("acknowledge", "resolve"):
            r = await env.client.post(f"{URL}/{incident}/{action}", headers=viewer)
            assert r.status_code == 403
        r = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "real"}, headers=viewer)
        assert r.status_code == 403
        r = await env.client.post(f"{URL}/{incident}/acknowledge", headers=await _headers(env, SUPERVISOR))
        assert r.status_code == 200

    run(migrated_db, scenario)


def test_life_with_audit(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        head = await _headers(env, SUPERVISOR)
        incident = await _make(env, migrated_db)
        r = await env.client.post(f"{URL}/{incident}/acknowledge", headers=head)
        data = r.json()["data"]
        assert data["status"] == "acknowledged" and data["acknowledged_by"].startswith("supervisor-")
        assert (await env.client.post(f"{URL}/{incident}/acknowledge", headers=head)).status_code == 409
        r = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "false_alert"}, headers=head)
        assert r.json()["data"]["mark"] == "false_alert"
        bad = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "maybe"}, headers=head)
        assert bad.status_code == 422
        r = await env.client.post(f"{URL}/{incident}/resolve", headers=head)
        data = r.json()["data"]
        assert data["status"] == "resolved" and data["resolved_reason"] == "user"
        assert (await env.client.post(f"{URL}/{incident}/resolve", headers=head)).status_code == 409
        # The mark can still change after resolving.
        r = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "real"}, headers=head)
        assert r.json()["data"]["mark"] == "real"
        for action in ("incident.acknowledge", "incident.mark", "incident.resolve"):
            expected = 2 if action == "incident.mark" else 1
            assert await _audit_count(env, incident, action) == expected

    run(migrated_db, scenario)


def test_idempotency_key_returns_the_same_result_and_audits_once(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        head = await _headers(env, ADMIN)
        incident = await _make(env, migrated_db)
        keyed = {**head, "Idempotency-Key": f"k-{uuid.uuid4()}"}
        first = await env.client.post(f"{URL}/{incident}/acknowledge", headers=keyed)
        again = await env.client.post(f"{URL}/{incident}/acknowledge", headers=keyed)
        assert first.status_code == again.status_code == 200
        assert first.json() == again.json()
        assert await _audit_count(env, incident, "incident.acknowledge") == 1
        # A different key on a finished step is a real conflict.
        other = {**head, "Idempotency-Key": f"k-{uuid.uuid4()}"}
        assert (await env.client.post(f"{URL}/{incident}/acknowledge", headers=other)).status_code == 409
        marked = {**head, "Idempotency-Key": f"k-{uuid.uuid4()}"}
        one = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "real"}, headers=marked)
        two = await env.client.post(f"{URL}/{incident}/mark", json={"mark": "real"}, headers=marked)
        assert one.json() == two.json()
        assert await _audit_count(env, incident, "incident.mark") == 1

    run(migrated_db, scenario)


def test_search_finds_zone_and_rule_names_across_pages(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, head = await setup_published(env)
        zone_hit = await _make(env, fresh_db, subject_id=ZONE_KEY)
        rule_hit = await _make(env, fresh_db, rule_key=RULE_KEY)
        await _make(env, fresh_db)
        r = await env.client.get(URL, params={"q": "BOIL", "page_size": 1}, headers=head)
        data = r.json()["data"]
        assert r.status_code == 200 and data["total"] == 2  # both, though one page holds one
        r = await env.client.get(URL, params={"q": "staffed"}, headers=head)
        assert [i["id"] for i in r.json()["data"]["items"]] == [str(rule_hit)]
        r = await env.client.get(URL, params={"q": "nothing like this"}, headers=head)
        assert r.json()["data"]["total"] == 0
        one = (await env.client.get(f"{URL}/{zone_hit}", headers=head)).json()["data"]
        assert one["repeats"] == 0 and one["last_repeat_at"] is None

    run(fresh_db, scenario)


def test_a_camera_alert_is_named_after_the_camera(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera_id, head = await setup_published(env)
        row = await _make(env, fresh_db, subject_id=camera_id, measure="camera_health")
        r = await env.client.get(f"{URL}/{row}", headers=head)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["subject_name"].startswith("cam-")

    run(fresh_db, scenario)

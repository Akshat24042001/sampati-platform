"""Change log filters (A-09): by person, type and time range."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from backend.app.modules.access.permissions import OWNER, VIEWER
from backend.tests.appclient import Env, run

AUDIT_URL = "/api/v1/logs/audit"


def test_filter_by_person_type_and_dates(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        owner = await env.make_user(OWNER)
        viewer = await env.make_user(VIEWER)
        _, token = await env.login(owner)
        _, theirs = await env.login(viewer)
        headers = {"Authorization": f"Bearer {token}"}
        me = await env.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {theirs}"})
        who = me.json()["data"]["id"]

        async def ask(**params: str) -> list[dict[str, str]]:
            r = await env.client.get(AUDIT_URL, params=params, headers=headers)
            assert r.status_code == 200, r.text
            data = r.json()["data"]
            assert data["total"] == len(data["items"])
            items: list[dict[str, str]] = data["items"]
            return items

        mine = await ask(actor_user_id=who)
        assert mine and {e["actor_user_id"] for e in mine} == {who}
        assert await ask(actor_user_id=who, entity_type="rule") == []
        assert await ask(actor_user_id=who, entity_type="session") != []
        now = datetime.now(UTC)
        hour = timedelta(hours=1)
        around = {"date_from": (now - hour).isoformat(), "date_to": (now + hour).isoformat()}
        assert len(await ask(actor_user_id=who, **around)) == len(mine)
        assert await ask(actor_user_id=who, date_from=(now + hour).isoformat()) == []
        assert await ask(actor_user_id=who, date_to=(now - hour).isoformat()) == []

    run(migrated_db, scenario)

"""GET /api/v1/rules: published rules with their seconds, for people who may view incidents."""

from __future__ import annotations

from backend.app.modules.access.permissions import SUPPORT, VIEWER
from backend.tests.appclient import Env, run
from tools.seed_demo import RULE_SECONDS, ZONE_KEY, seed

URL = "/api/v1/rules"


def test_lists_the_published_rule_with_its_seconds(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await seed(fresh_db)
        _, token = await env.login(await env.make_user(VIEWER))
        r = await env.client.get(URL, headers={"authorization": f"Bearer {token}"})
        assert r.status_code == 200 and r.json()["error"] is None
        (rule,) = r.json()["data"]
        assert rule["for_seconds"] == RULE_SECONDS and rule["zone_ids"] == [str(ZONE_KEY)]
        assert rule["measure"] == "people_in_zone"

    run(fresh_db, scenario)


def test_needs_incidents_view(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        assert (await env.client.get(URL)).status_code == 401
        _, token = await env.login(await env.make_user(SUPPORT))
        assert (await env.client.get(URL, headers={"authorization": f"Bearer {token}"})).status_code == 403

    run(fresh_db, scenario)

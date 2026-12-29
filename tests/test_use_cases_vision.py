"""Backend and vision read the same signed list of sold use cases (D73). Neither may import the other."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import create_async_engine

from backend.tests.appclient import Env, run
from backend.tests.conftest import fresh_db as fresh_db
from backend.tests.incident_helpers import site_id, vision_url
from backend.tests.test_use_cases import open_site
from vision.setup_reader import SetupReader


def test_the_camera_program_follows_the_same_list(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await open_site(env)
        await site.sell({"Counter empty": None})
        assert (await site.add("Counter empty")).status_code == 201
        assert (await site.add(None, site.aivaura, name="Made by Aivaura")).status_code == 201
        done = await env.client.post("/api/v1/versions/draft/publish", json={"note": ""}, headers=site.owner)
        assert done.status_code == 200, done.text
        place = await site_id(env)
        engine = create_async_engine(vision_url(fresh_db))
        try:
            reader = SetupReader(engine)
            await reader.connect()

            async def running() -> list[str]:
                loaded = await reader.load_rules(place)
                assert loaded is not None
                return sorted(rule.name for rule in loaded[1])

            assert await running() == ["A rule", "Made by Aivaura"]
            before = await reader.settings_stamp(place)
            await site.sell({"Night entry": None})
            assert await running() == ["Made by Aivaura"]
            assert await reader.settings_stamp(place) != before  # so it is picked up without a restart
            await site.sell({"Counter empty": None})
            assert await running() == ["A rule", "Made by Aivaura"]
        finally:
            await engine.dispose()

    run(fresh_db, scenario)

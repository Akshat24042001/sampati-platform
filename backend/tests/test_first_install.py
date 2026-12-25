"""A brand new install without the demo: a site exists, and the first Owner is asked for once."""

from __future__ import annotations

import asyncio
import getpass
import sys
from collections.abc import Iterator

import pytest
from sqlalchemy import select

from backend.app.core.config import get_settings
from backend.app.core.database import make_engine
from backend.app.core.site_models import Site
from backend.app.modules.access import cli
from backend.tests.appclient import PASSWORD, Env, run
from tools import seed_demo


@pytest.fixture
def new_install(fresh_db: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    url = get_settings().database_url(database=fresh_db)
    for module in (cli, seed_demo):
        monkeypatch.setattr(module, "make_engine", lambda *_: make_engine(url))
    yield fresh_db


def test_an_empty_site_is_made_once_and_the_demo_stays_out(new_install: str) -> None:
    assert asyncio.run(seed_demo.site_only()) is True
    assert asyncio.run(seed_demo.site_only()) is False
    assert seed_demo.main([]) == 0  # a later start without --no-demo

    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            assert (await session.scalars(select(Site.name))).all() == [seed_demo.EMPTY_SITE_NAME]
        _, token = await env.login(await env.make_user("Owner"))
        cameras = await env.client.get("/api/v1/cameras", headers={"Authorization": f"Bearer {token}"})
        assert cameras.status_code == 200 and cameras.json()["data"] == []

    run(new_install, scenario)


def test_the_first_owner_is_asked_for_until_it_is_right(
    new_install: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    typed = iter(["short", "short", PASSWORD, "different", PASSWORD, PASSWORD])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda _: " Boss ")
    monkeypatch.setattr(getpass, "getpass", lambda _: next(typed))
    assert cli.main(["first-owner"]) == 0
    assert next(typed, None) is None
    assert cli.main(["first-owner"]) == 0  # somebody can sign in, so nothing is asked

    async def scenario(env: Env) -> None:
        assert (await env.login("boss"))[0] == 200

    run(new_install, scenario)

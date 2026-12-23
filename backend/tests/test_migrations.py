"""Alembic up and down on a fresh throwaway database."""

from __future__ import annotations

import asyncio

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import ROOT_DIR, get_settings
from backend.app.modules.rules import service as rules
from backend.app.modules.zones import service as zones
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.version_helpers import ZONE_KEY, setup_published


async def _tables(url: URL) -> set[str]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        names = set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
    await engine.dispose()
    return names


def test_upgrade_then_downgrade(test_db_url: URL, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAMPATI_DB_NAME", test_db_url.database or "")
    get_settings.cache_clear()
    try:
        cfg = Config(str(ROOT_DIR / "backend" / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
        command.upgrade(cfg, "head")
        assert {
            "sites",
            "audit_log",
            "users",
            "roles",
            "role_permissions",
            "sessions",
            "setting_values",
            "cameras",
            "config_versions",
            "zones",
            "zone_cameras",
            "rules",
            "zone_samples",
            "zone_state_periods",
            "camera_health_periods",
            "incidents",
            "incident_media",
            "vision_watermarks",
            "vision_status",
        } <= asyncio.run(_tables(test_db_url))
        command.downgrade(cfg, "base")
        assert not {"sites", "audit_log", "users", "incidents", "zone_samples"} & asyncio.run(
            _tables(test_db_url)
        )
    finally:
        get_settings.cache_clear()


def test_zone_purpose_column_is_filled_for_published_zones(
    fresh_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def change(env: Env) -> None:
        _, admin = await setup_published(env)
        url = f"/api/v1/zones/{ZONE_KEY}"
        assert (await env.client.patch(url, json={"purpose": "keep_clear"}, headers=admin)).status_code == 200
        await env.client.post("/api/v1/versions/draft/publish", json={}, headers=admin)

    async def check(env: Env) -> None:
        async with env.factory() as session:
            site = await site_id(env)
            found = []
            for number in (1, 2):
                version = await rules.get_version_by_number(session, site, number)
                assert version is not None
                found += [z.purpose for z in await zones.list_for_version(session, version.id)]
        assert found == ["keep_clear", "keep_clear"]

    run(fresh_db, change)
    monkeypatch.setenv("SAMPATI_DB_NAME", fresh_db)
    get_settings.cache_clear()
    try:
        cfg = Config(str(ROOT_DIR / "backend" / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
        command.downgrade(cfg, "0017")
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()
    run(fresh_db, check)

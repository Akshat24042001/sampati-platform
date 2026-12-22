"""Incident snapshot route: login and incidents.view, only files inside the media folder, plain 404s."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.access.permissions import VIEWER
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id, vision_url
from contracts.db.tables import incident_media

JPEG = b"\xff\xd8\xff\xe0blurred"


async def _incident(env: Env, db: str) -> uuid.UUID:
    created = await insert_incident(db, incident_values(await site_id(env)))
    assert created is not None
    return created


async def _media(db: str, incident: uuid.UUID, path: str) -> None:
    engine = create_async_engine(vision_url(db))
    try:
        async with engine.begin() as conn:
            await conn.execute(
                incident_media.insert().values(incident_id=incident, kind="snapshot", path=path)
            )
    finally:
        await engine.dispose()


def test_snapshot_is_served_to_viewers_only_from_the_media_folder(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_MEDIA_DIR", str(tmp_path / "media"))
    (tmp_path / "media" / "site").mkdir(parents=True)
    (tmp_path / "media" / "site" / "a.jpg").write_bytes(JPEG)
    (tmp_path / "secret.jpg").write_bytes(b"not for you")

    async def scenario(env: Env) -> None:
        good = await _incident(env, migrated_db)
        escaped = await _incident(env, migrated_db)
        nofile = await _incident(env, migrated_db)
        nopicture = await _incident(env, migrated_db)
        await _media(migrated_db, good, "site/a.jpg")
        await _media(migrated_db, escaped, "../secret.jpg")
        await _media(migrated_db, nofile, "site/missing.jpg")
        _, token = await env.login(await env.make_user(VIEWER))
        head = {"authorization": f"Bearer {token}"}
        url = "/api/v1/incidents/{}/snapshot"
        assert (await env.client.get(url.format(good))).status_code == 401
        reply = await env.client.get(url.format(good), headers=head)
        assert reply.status_code == 200 and reply.content == JPEG
        assert reply.headers["content-type"] == "image/jpeg"
        for other in (escaped, nofile, nopicture, uuid.uuid4()):
            refused = await env.client.get(url.format(other), headers=head)
            assert refused.status_code == 404 and refused.json()["error"]

    run(migrated_db, scenario)

"""Alert times and picture strip in the API (A-10, A-11): times returned, strip listed and served safely."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.access.permissions import VIEWER
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id, vision_url
from contracts.db.tables import incident_media

JPEG = b"\xff\xd8\xff\xe0strip"
START = datetime(2026, 12, 23, 8, 32, 10, tzinfo=UTC)


async def _strip(db: str, incident: uuid.UUID, rows: list[tuple[int, str]]) -> None:
    engine = create_async_engine(vision_url(db))
    try:
        async with engine.begin() as conn:
            for position, path in rows:
                values = {
                    "incident_id": incident,
                    "kind": "strip",
                    "path": path,
                    "position": position,
                    "taken_at": START + timedelta(seconds=30 * position),
                }
                await conn.execute(incident_media.insert().values(**values))
    finally:
        await engine.dispose()


def test_times_and_strip_come_back_and_old_alerts_still_load(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_MEDIA_DIR", str(tmp_path / "media"))
    (tmp_path / "media" / "site").mkdir(parents=True)
    (tmp_path / "media" / "site" / "i-strip-0.jpg").write_bytes(JPEG)
    (tmp_path / "secret.jpg").write_bytes(b"not for you")
    end = START + timedelta(seconds=210)

    async def scenario(env: Env) -> None:
        site = await site_id(env)
        ended = await insert_incident(
            migrated_db,
            incident_values(
                site, condition_since=START, condition_ended_at=end, condition_end_reason="unknown"
            ),
        )
        old = await insert_incident(migrated_db, incident_values(site))
        assert ended is not None and old is not None
        await _strip(migrated_db, ended, [(0, "site/i-strip-0.jpg"), (1, "../secret.jpg")])
        _, token = await env.login(await env.make_user(VIEWER))
        head = {"authorization": f"Bearer {token}"}

        got = (await env.client.get(f"/api/v1/incidents/{ended}", headers=head)).json()["data"]
        assert datetime.fromisoformat(got["condition_since"]) == START
        assert datetime.fromisoformat(got["condition_ended_at"]) == end
        assert got["condition_end_reason"] == "unknown"
        plain = (await env.client.get(f"/api/v1/incidents/{old}", headers=head)).json()["data"]
        assert plain["condition_ended_at"] is None and plain["condition_end_reason"] is None

        strip = (await env.client.get(f"/api/v1/incidents/{ended}/strip", headers=head)).json()["data"]
        assert [s["position"] for s in strip] == [0, 1]
        assert datetime.fromisoformat(strip[1]["taken_at"]) == START + timedelta(seconds=30)
        empty = await env.client.get(f"/api/v1/incidents/{old}/strip", headers=head)
        assert empty.status_code == 200 and empty.json()["data"] == []

        url = f"/api/v1/incidents/{ended}/strip/{{}}"
        assert (await env.client.get(url.format(0))).status_code == 401
        picture = await env.client.get(url.format(0), headers=head)
        assert picture.status_code == 200 and picture.content == JPEG
        for refused in (1, 7):  # outside the media folder, and no such picture
            reply = await env.client.get(url.format(refused), headers=head)
            assert reply.status_code == 404 and reply.json()["error"]

    run(migrated_db, scenario)

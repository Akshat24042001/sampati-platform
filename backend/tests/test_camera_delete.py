"""Removing a camera: hidden everywhere, refused while it has zones, row and audit kept.

That vision skips a removed camera is tested in tests/test_vision_service.py (backend never imports vision).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from backend.app.modules.access.permissions import ADMIN, VIEWER
from backend.app.modules.cameras import service as cameras
from backend.app.modules.cameras.models import Camera
from backend.app.modules.logs.models import AuditLog
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from backend.tests.version_helpers import setup_published

URL = "/api/v1/cameras"


def test_delete_camera_hides_it_and_keeps_the_row(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        async with env.factory() as session:
            camera = await cameras.create_file_camera(
                session, site, f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
            )
            await session.commit()
            cid = camera.id
        _, viewer = await env.login(await env.make_user(VIEWER))
        _, token = await env.login(await env.make_user(ADMIN))
        admin = {"authorization": f"Bearer {token}"}
        refused = await env.client.delete(f"{URL}/{cid}", headers={"authorization": f"Bearer {viewer}"})
        assert refused.status_code == 403

        done = await env.client.delete(f"{URL}/{cid}", headers=admin)

        assert done.status_code == 200 and done.json() == {"data": None, "error": None}
        listed = (await env.client.get(URL, headers=admin)).json()["data"]
        assert str(cid) not in [c["id"] for c in listed]
        assert (await env.client.get(f"{URL}/{cid}", headers=admin)).status_code == 404
        async with env.factory() as session:
            row = await session.get(Camera, cid)
            assert row is not None and row.deleted_at and row.deleted_by and not row.enabled
            actions = await session.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(cid)))
            assert "camera.delete" in actions.all()

    run(fresh_db, scenario)


def test_delete_camera_with_zones_is_refused(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        cid, admin = await setup_published(env)
        r = await env.client.delete(f"{URL}/{cid}", headers=admin)
        assert r.status_code == 409 and r.json()["error"] == "Remove or move its zones first."
        assert (await env.client.get(f"{URL}/{cid}", headers=admin)).status_code == 200

    run(fresh_db, scenario)

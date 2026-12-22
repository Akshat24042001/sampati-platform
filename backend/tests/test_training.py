"""Training pictures (D48): owner-only guard, collections, upload, labels and audit, picture view,
accuracy check request and "Use the best level", export zip, cleanup of old files and rows."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from sqlalchemy import func, select, update

from backend.app.core.security import utcnow
from backend.app.modules.access.permissions import ADMIN, OWNER
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.settings import service as settings_service
from backend.app.modules.training import worker
from backend.app.modules.training.models import TrainingCheck, TrainingSample
from backend.app.modules.training.service import older_than
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from contracts.training import TRAINING_DIR_ENV

URL = "/api/v1/training"
WIDTH, HEIGHT = 40, 64


@pytest.fixture(autouse=True)
def _training_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(TRAINING_DIR_ENV, str(tmp_path))
    return tmp_path


def _jpeg() -> bytes:
    ok, data = cv2.imencode(".jpg", np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8))
    assert ok
    return bytes(data.tobytes())


async def _headers(env: Env, role: str) -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return {"Authorization": f"Bearer {token}"}


async def _actions(env: Env) -> list[str]:
    async with env.factory() as session:
        return list(await session.scalars(select(AuditLog.action).where(AuditLog.action.like("training%"))))


async def _upload_bin(env: Env, owner: dict[str, str]) -> tuple[str, list[dict[str, Any]]]:
    made = await env.client.post(f"{URL}/collections", json={}, headers=owner)
    assert made.status_code == 201, made.text
    cid = made.json()["data"]["id"]
    assert made.json()["data"]["status"] == "uploads" and made.json()["data"]["name"] == "Uploaded pictures"
    samples = []
    for _ in range(2):
        sent = await env.client.post(
            f"{URL}/collections/{cid}/pictures",
            content=_jpeg(),
            headers={**owner, "Content-Type": "image/jpeg"},
        )
        assert sent.status_code == 201, sent.text
        samples.append(sent.json()["data"])
    return cid, samples


def test_only_the_owner(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await site_id(env)
        assert (await env.client.get(f"{URL}/collections")).status_code == 401
        refused = await env.client.get(f"{URL}/collections", headers=await _headers(env, ADMIN))
        assert refused.status_code == 403 and refused.json()["data"] is None
        allowed = await env.client.get(f"{URL}/collections", headers=await _headers(env, OWNER))
        assert allowed.status_code == 200

    run(migrated_db, scenario)


def test_camera_collection_window(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        async with env.factory() as session:
            cam = await cameras.create_file_camera(
                session, site, f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
            )
            await session.commit()
        owner = await _headers(env, OWNER)
        no_end = await env.client.post(f"{URL}/collections", json={"camera_id": str(cam.id)}, headers=owner)
        assert no_end.status_code == 422
        past = (utcnow() - timedelta(hours=1)).isoformat()
        late = await env.client.post(
            f"{URL}/collections", json={"camera_id": str(cam.id), "ends_at": past}, headers=owner
        )
        assert late.status_code == 422
        end = (utcnow() + timedelta(hours=1)).isoformat()
        made = await env.client.post(
            f"{URL}/collections", json={"camera_id": str(cam.id), "ends_at": end}, headers=owner
        )
        data = made.json()["data"]
        assert made.status_code == 201 and data["status"] == "collecting"
        assert data["every_seconds"] == 30 and data["max_pictures"] == 500
        too_many = await env.client.post(
            f"{URL}/collections",
            json={"camera_id": str(cam.id), "ends_at": end, "max_pictures": 99999},
            headers=owner,
        )
        assert too_many.status_code == 422
        stopped = await env.client.post(f"{URL}/collections/{data['id']}/stop", headers=owner)
        assert stopped.status_code == 200 and stopped.json()["data"]["status"] == "finished"
        assert (
            await env.client.post(f"{URL}/collections/{data['id']}/stop", headers=owner)
        ).status_code == 409
        refused = await env.client.post(
            f"{URL}/collections/{data['id']}/pictures", content=_jpeg(), headers=owner
        )
        assert refused.status_code == 409
        assert sorted(set(await _actions(env))) == ["training_collection.create", "training_collection.stop"]

    run(migrated_db, scenario)


def test_upload_label_view_and_audit(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await site_id(env)
        owner = await _headers(env, OWNER)
        items = (await env.client.get("/api/v1/ppe/items", headers=owner)).json()["data"]
        cid, samples = await _upload_bin(env, owner)
        bad = await env.client.post(
            f"{URL}/collections/{cid}/pictures", content=b"not a picture", headers=owner
        )
        assert bad.status_code == 422
        sid, item = samples[0]["id"], items[0]["id"]
        marked = await env.client.put(
            f"{URL}/samples/{sid}/labels", json={"item_id": item, "value": "yes"}, headers=owner
        )
        assert marked.status_code == 200 and marked.json()["data"]["labels"] == {item: "yes"}
        changed = await env.client.put(
            f"{URL}/samples/{sid}/labels", json={"item_id": item, "value": "unsure"}, headers=owner
        )
        assert changed.json()["data"]["labels"] == {item: "unsure"}
        unknown = await env.client.put(
            f"{URL}/samples/{sid}/labels", json={"item_id": str(uuid.uuid4()), "value": "no"}, headers=owner
        )
        assert unknown.status_code == 404
        listed = (await env.client.get(f"{URL}/collections/{cid}/samples", headers=owner)).json()["data"]
        assert [s["labels"] for s in listed] == [{item: "unsure"}, {}]
        picture = await env.client.get(f"{URL}/samples/{sid}/picture", headers=owner)
        assert picture.status_code == 200 and picture.headers["cache-control"] == "no-store"
        assert picture.headers["content-type"] == "image/jpeg" and picture.content == _jpeg()
        admin = await _headers(env, ADMIN)
        assert (await env.client.get(f"{URL}/samples/{sid}/picture", headers=admin)).status_code == 403
        cols = (await env.client.get(f"{URL}/collections", headers=owner)).json()["data"]
        assert [(c["pictures"], c["marked"]) for c in cols if c["id"] == cid] == [(2, 1)]
        actions = await _actions(env)
        assert actions.count("training_sample.upload") == 2
        assert actions.count("training_label.set") == 2 and actions.count("training_sample.view") == 1

    run(migrated_db, scenario)


def test_check_request_and_use_the_best_level(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        owner = await _headers(env, OWNER)
        assert (await env.client.post(f"{URL}/checks", headers=owner)).status_code == 422  # nothing marked
        items = (await env.client.get("/api/v1/ppe/items", headers=owner)).json()["data"]
        _, samples = await _upload_bin(env, owner)
        await env.client.put(
            f"{URL}/samples/{samples[0]['id']}/labels",
            json={"item_id": items[0]["id"], "value": "no"},
            headers=owner,
        )
        made = await env.client.post(f"{URL}/checks", headers=owner)
        check = made.json()["data"]
        assert made.status_code == 201 and check["status"] == "pending" and check["result"] is None
        early = await env.client.post(f"{URL}/checks/{check['id']}/apply", headers=owner)
        assert early.status_code == 409
        score = {"level": 0.45, "right": 1, "missed": 0, "false_alarms": 0}
        result = {
            "current_level": 0.3,
            "pictures": 1,
            "items": [
                {"item_id": items[0]["id"], "name": "Helmet", "marked": 1, "now": score, "best": score}
            ],
            "best_level": 0.45,
            "best_right": 1,
            "best_marked": 1,
        }
        async with env.factory() as session:  # what vision writes when it has run the model
            stmt = update(TrainingCheck).where(TrainingCheck.id == uuid.UUID(check["id"]))
            await session.execute(stmt.values(status="done", result=result, finished_at=utcnow()))
            await session.commit()
        latest = (await env.client.get(f"{URL}/checks", headers=owner)).json()["data"]
        assert latest[0]["status"] == "done" and latest[0]["result"]["best_level"] == 0.45
        applied = await env.client.post(f"{URL}/checks/{check['id']}/apply", headers=owner)
        assert applied.status_code == 200 and applied.json()["data"]["level"] == 0.45
        async with env.factory() as session:
            assert (await settings_service.effective(session, site, "ppe.min_score"))[0] == 0.45

    run(fresh_db, scenario)


def test_export_zip_contents(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        await site_id(env)
        owner = await _headers(env, OWNER)
        items = (await env.client.get("/api/v1/ppe/items", headers=owner)).json()["data"]
        cid, samples = await _upload_bin(env, owner)
        sid = samples[0]["id"]
        await env.client.put(
            f"{URL}/samples/{sid}/labels", json={"item_id": items[0]["id"], "value": "yes"}, headers=owner
        )
        got = await env.client.get(f"{URL}/export?collection_id={cid}", headers=owner)
        assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
        assert got.headers["cache-control"] == "no-store"
        archive = zipfile.ZipFile(io.BytesIO(got.content))
        assert sorted(archive.namelist()) == ["coco.json", f"images/{sid}.jpg", "labels.json"]
        labels = json.loads(archive.read("labels.json"))
        assert labels["format"] == "sampati-training-1"
        assert [s["labels"] for s in labels["samples"]] == [{items[0]["id"]: "yes"}]
        coco = json.loads(archive.read("coco.json"))
        assert coco["images"][0]["width"] == WIDTH and coco["images"][0]["height"] == HEIGHT
        assert coco["annotations"][0]["attributes"] == {"worn": "yes"}
        assert coco["annotations"][0]["bbox"] == [0.0, 0.0, float(WIDTH), float(HEIGHT)]
        assert "training.export" in await _actions(env)

    run(migrated_db, scenario)


def test_cleanup_deletes_old_files_and_rows(migrated_db: str, _training_dir: Path) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        owner = await _headers(env, OWNER)
        _, samples = await _upload_bin(env, owner)
        old_id = uuid.UUID(samples[0]["id"])
        async with env.factory() as session:
            old = await session.get(TrainingSample, old_id)
            assert old is not None
            old_file = _training_dir / old.path
            stamp = older_than(utcnow(), 31)
            await session.execute(
                update(TrainingSample).where(TrainingSample.id == old_id).values(created_at=stamp)
            )
            await session.commit()
        assert old_file.is_file()
        async with env.factory() as session:
            assert await worker.cleanup(session, site, utcnow()) == 1
            await session.commit()
        assert not old_file.exists()
        async with env.factory() as session:
            left = await session.scalar(
                select(func.count()).select_from(TrainingSample).where(TrainingSample.site_id == site)
            )
            assert left is not None and left >= 1
            assert await session.get(TrainingSample, old_id) is None
            assert await worker.cleanup(session, site, utcnow()) == 0
        assert "training_sample.cleanup" in await _actions(env)

    run(migrated_db, scenario)

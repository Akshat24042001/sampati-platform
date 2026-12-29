"""Users screen API (A-08): list, add, change, reset password, the guards and the audit entries."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from backend.app.core.errors import ConflictError
from backend.app.modules.access import users_service
from backend.app.modules.access.models import User
from backend.app.modules.access.permissions import ADMIN, OWNER, SUPERVISOR, VIEWER
from backend.app.modules.access.principal import Principal
from backend.app.modules.logs.models import AuditLog
from backend.tests.appclient import PASSWORD, Env, run

URL = "/api/v1/users"
NEW_PASSWORD = "another long password"


async def _signed_in(env: Env, role: str) -> tuple[str, str, dict[str, str]]:
    name = await env.make_user(role)
    _, token = await env.login(name)
    headers = {"Authorization": f"Bearer {token}"}
    me = await env.client.get("/api/v1/auth/me", headers=headers)
    return name, me.json()["data"]["id"], headers


async def _id_of(env: Env, name: str) -> str:
    async with env.factory() as session:
        return str(await session.scalar(select(User.id).where(User.username == name)))


def test_add_list_change_reset_and_audit(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, _, owner = await _signed_in(env, OWNER)
        name = f"new-{uuid.uuid4().hex[:8]}"
        body = {"username": name.upper(), "role": VIEWER, "password": PASSWORD}
        short = await env.client.post(URL, json=body | {"password": "short"}, headers=owner)
        assert short.status_code == 400 and "at least" in short.json()["error"]
        made = await env.client.post(URL, json=body, headers=owner)
        assert made.status_code == 201, made.text
        user = made.json()["data"]
        assert user["username"] == name and user["is_active"] is True
        assert (await env.client.post(URL, json=body, headers=owner)).status_code == 409
        listed = await env.client.get(URL, headers=owner)
        assert name in [u["username"] for u in listed.json()["data"]]
        assert "password" not in listed.text and "argon2" not in listed.text

        _, token = await env.login(name)
        theirs = {"Authorization": f"Bearer {token}"}
        one = f"{URL}/{user['id']}"
        changed = await env.client.patch(one, json={"role": SUPERVISOR}, headers=owner)
        assert changed.json()["data"]["role"] == SUPERVISOR
        reset = f"{one}/reset-password"
        assert (await env.client.post(reset, json={"password": "short"}, headers=owner)).status_code == 400
        done = await env.client.post(reset, json={"password": NEW_PASSWORD}, headers=owner)
        assert done.status_code == 200
        assert (await env.client.get("/api/v1/auth/me", headers=theirs)).status_code == 401
        assert (await env.login(name))[0] == 401
        status_code, token = await env.login(name, NEW_PASSWORD)
        assert status_code == 200

        theirs = {"Authorization": f"Bearer {token}"}
        off = await env.client.patch(one, json={"is_active": False}, headers=owner)
        assert off.json()["data"]["is_active"] is False
        assert (await env.client.get("/api/v1/auth/me", headers=theirs)).status_code == 401
        assert (await env.login(name, NEW_PASSWORD))[0] == 401
        on = await env.client.patch(one, json={"is_active": True}, headers=owner)
        assert on.json()["data"]["is_active"] is True
        # The old session stays ended after switching on again.
        assert (await env.client.get("/api/v1/auth/me", headers=theirs)).status_code == 401

        async with env.factory() as session:
            rows = (await session.scalars(select(AuditLog).where(AuditLog.entity_id == user["id"]))).all()
        actions = [r.action for r in rows if r.action.startswith("user.")]
        assert sorted(actions) == ["user.create", "user.password_reset", *["user.update"] * 3]
        assert not any(NEW_PASSWORD in str((r.old_value, r.new_value)) for r in rows)

    run(migrated_db, scenario)


def test_guards(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        owner_name, owner_id, owner = await _signed_in(env, OWNER)
        _, admin_id, admin = await _signed_in(env, ADMIN)
        _, _, supervisor = await _signed_in(env, SUPERVISOR)
        assert (await env.client.get(URL)).status_code == 401
        assert (await env.client.get(URL, headers=supervisor)).status_code == 403

        for headers, user_id in ((owner, owner_id), (admin, admin_id)):
            for body in ({"is_active": False}, {"role": VIEWER}):
                r = await env.client.patch(f"{URL}/{user_id}", json=body, headers=headers)
                assert r.status_code == 409 and "your" in r.json()["error"]

        new_owner = {"username": f"o-{uuid.uuid4().hex[:8]}", "role": OWNER, "password": PASSWORD}
        assert (await env.client.post(URL, json=new_owner, headers=admin)).status_code == 403
        viewer_id = await _id_of(env, await env.make_user(VIEWER))
        promoted = await env.client.patch(f"{URL}/{viewer_id}", json={"role": OWNER}, headers=admin)
        assert promoted.status_code == 403
        for body in ({"is_active": False}, {"role": VIEWER}):
            r = await env.client.patch(f"{URL}/{owner_id}", json=body, headers=admin)
            assert r.status_code == 403
        reset = await env.client.post(
            f"{URL}/{owner_id}/reset-password", json={"password": NEW_PASSWORD}, headers=admin
        )
        assert reset.status_code == 403
        assert (await env.login(owner_name))[0] == 200
        missing = await env.client.patch(f"{URL}/{uuid.uuid4()}", json={"is_active": False}, headers=owner)
        assert missing.status_code == 404
        support = await env.client.patch(f"{URL}/{viewer_id}", json={"role": "Support"}, headers=owner)
        assert support.status_code == 422

    run(migrated_db, scenario)


def test_last_owner_stays(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        only = uuid.UUID(await _id_of(env, await env.make_user(OWNER)))
        # Over HTTP the only Owner is also the caller, so ask the service as another Owner would.
        other = Principal(uuid.uuid4(), uuid.uuid4(), "other", OWNER, frozenset())
        async with env.factory() as session:
            with pytest.raises(ConflictError, match="one Owner"):
                await users_service.change_user(session, other, only, is_active=False)
            with pytest.raises(ConflictError, match="one Owner"):
                await users_service.change_user(session, other, only, role=ADMIN)

    run(fresh_db, scenario)

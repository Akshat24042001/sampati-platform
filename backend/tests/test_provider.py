"""Aivaura's login and the signed feature list (D68), including attempts to get around them."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text, update

from backend.app.core.security import utcnow
from backend.app.modules.access import service as access
from backend.app.modules.access.models import User
from backend.app.modules.features import accounts, catalog
from backend.app.modules.features import service as features
from backend.app.modules.features.models import ProviderAccount
from backend.app.modules.provider import service, totp
from backend.tests.appclient import PASSWORD, Env, run
from backend.tests.incident_helpers import site_id

NAME = "aivaura"
SECRET_PASSWORD = "a long provider pass"
P = "/api/v1/provider"


class Codes:
    """A phone: gives a code that has not been used yet."""

    def __init__(self, secret: str, recovery: str) -> None:
        self.secret, self.recovery = secret, recovery

    def now(self, step: int = 0) -> str:
        return totp.code_at(self.secret, int(time.time()) // totp.STEP_SECONDS + step)


async def set_up(env: Env, *, keep_all: bool = False) -> Codes:
    await site_id(env)
    async with env.factory() as session:
        secret, recovery = await service.set_up(session, NAME, SECRET_PASSWORD, keep_all=keep_all)
        await session.commit()
    return Codes(secret, recovery)


async def sign_in(env: Env, code: str, password: str = SECRET_PASSWORD) -> Any:
    return await env.client.post(f"{P}/login", json={"username": NAME, "password": password, "code": code})


async def provider(env: Env, codes: Codes, step: int = 0) -> dict[str, str]:
    r = await sign_in(env, codes.now(step))
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


async def person(env: Env, role: str = "Owner") -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return {"Authorization": f"Bearer {token}"}


def body(plan: str, levels: dict[str, Any], password: str = SECRET_PASSWORD, **limits: Any) -> dict[str, Any]:
    return {"plan": plan, "levels": levels, "limits": limits, "password": password}


def test_rfc_6238_codes() -> None:
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # the RFC's own test key
    assert totp.code_at(secret, 59 // 30) == "287082"
    assert totp.code_at(secret, 1111111109 // 30) == "081804"


def test_before_setup_nothing_is_there(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        owner = await person(env)
        assert (await sign_in(env, "123456")).status_code == 404
        assert (await env.client.get(f"{P}/state", headers=owner)).status_code == 404
        me = (await env.client.get("/api/v1/auth/me", headers=owner)).json()["data"]
        assert me["technical"] is True

    run(fresh_db, scenario)


def test_sign_in_needs_password_and_a_fresh_code(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        assert (await sign_in(env, codes.now(), "wrong password here")).status_code == 401
        assert (await sign_in(env, "000000")).status_code == 401
        used = codes.now()
        first = await sign_in(env, used)
        assert first.status_code == 200
        assert first.json()["data"]["user"]["role"] == "Provider"
        assert first.json()["data"]["expires_in"] == access.PROVIDER_TOKEN_MINUTES * 60
        again = await sign_in(env, used)
        assert again.status_code == 401 and again.json()["error"] == service.WRONG
        # The ordinary sign in answers as if the name does not exist.
        status, _ = await env.login(NAME, SECRET_PASSWORD)
        assert status == 401

    run(fresh_db, scenario)


def test_locks_after_five_wrong_and_ends_sessions(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        inside = await provider(env, codes)
        for _ in range(service.MAX_WRONG):
            assert (await sign_in(env, "000000")).status_code == 401
        assert (await sign_in(env, codes.now(1))).status_code == 429
        assert (await env.client.get(f"{P}/state", headers=inside)).status_code == 404
        async with env.factory() as session:
            later = utcnow() + timedelta(minutes=service.LOCK_MINUTES, seconds=1)
            code = totp.code_at(codes.secret, int(later.timestamp()) // totp.STEP_SECONDS)
            assert (await service.login(session, NAME, SECRET_PASSWORD, code, None, later)).access_token

    run(fresh_db, scenario)


def test_recovery_code_works_once(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        assert (await sign_in(env, codes.recovery.lower())).status_code == 200
        assert (await sign_in(env, codes.recovery)).status_code == 401

    run(fresh_db, scenario)


@pytest.mark.parametrize("role", ["Owner", "Admin", "Supervisor", "Viewer"])
def test_client_people_find_nothing(fresh_db: str, role: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        head = await person(env, role)
        calls = [
            ("GET", "/state", None),
            ("PUT", "/features", body("full", {})),
            ("PUT", "/accounts/ai_key", {"value": "x"}),
            ("POST", "/codes", {"password": PASSWORD}),
            ("POST", "/password", {"password": PASSWORD, "new_password": PASSWORD}),
        ]
        for method, path, payload in calls:
            for headers in (head, {}):
                r = await env.client.request(method, P + path, json=payload, headers=headers)
                assert (r.status_code, r.json()["error"]) == (404, "Not found."), path
        if role in ("Owner", "Admin"):
            names = [
                u["username"] for u in (await env.client.get("/api/v1/users", headers=head)).json()["data"]
            ]
            assert NAME not in names

    run(fresh_db, scenario)


def test_owner_cannot_touch_or_make_the_provider(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        head = await person(env)
        async with env.factory() as session:
            account = await features.account(session)
            assert account is not None
        url = f"/api/v1/users/{account.user_id}"
        r = await env.client.post(f"{url}/reset-password", json={"password": PASSWORD}, headers=head)
        assert r.status_code == 404
        assert (await env.client.patch(url, json={"is_active": False}, headers=head)).status_code == 404
        new = {"username": "x", "password": PASSWORD, "role": "Provider"}
        assert (await env.client.post("/api/v1/users", json=new, headers=head)).status_code == 422

    run(fresh_db, scenario)


def test_features_change_at_once_and_need_the_password(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        owner = await person(env)
        head = await provider(env, codes)
        me = (await env.client.get("/api/v1/auth/me", headers=owner)).json()["data"]
        assert me["technical"] is False and me["features"]["permits"] == "off"
        assert "zones.manage" not in me["permissions"]
        full = dict(catalog.PLANS["full"])
        wrong = await env.client.put(f"{P}/features", json=body("full", full, "not this one"), headers=head)
        assert wrong.status_code == 422
        r = await env.client.put(f"{P}/features", json=body("full", full), headers=head)
        assert r.status_code == 200, r.text
        me = (await env.client.get("/api/v1/auth/me", headers=owner)).json()["data"]
        assert "zones.manage" in me["permissions"] and me["features"]["permits"] == "edit"
        state = (await env.client.get(f"{P}/state", headers=head)).json()["data"]
        assert (state["plan"], state["number"]) == ("full", 2)

    run(fresh_db, scenario)


def test_an_edited_or_copied_list_does_not_count(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        async with env.factory() as session:
            row = (await session.execute(text("SELECT body, signature FROM site_feature_sets"))).one()
            richer = row.body.replace('"permits": "off"', '"permits": "edit"')
            assert richer != row.body
            add = text(
                "INSERT INTO site_feature_sets (number, body, signature, created_by) VALUES (:n,:b,:s,'x')"
            )
            await session.execute(add, {"n": 2, "b": richer, "s": row.signature})  # edited
            await session.execute(add, {"n": 3, "b": row.body, "s": row.signature})  # an old one again
            await session.commit()
            found = await features.current(session)
            assert found.number == 1 and found.levels["permits"] == "off"

    run(fresh_db, scenario)


def test_the_app_cannot_edit_a_list_or_open_up_by_deleting(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        async with env.factory() as session:
            for statement in ("UPDATE site_feature_sets SET body = 'x'", "DELETE FROM site_feature_sets"):
                with pytest.raises(Exception, match="permission denied"):
                    await session.execute(text(statement))
                await session.rollback()
            # Even with another key in place, only the core is left. Today, Live and Alerts go on.
            await session.execute(update(ProviderAccount).values(public_key="AAAA"))
            assert (await features.current(session)).levels == catalog.CORE

    run(fresh_db, scenario)


def test_end_date_closes_extras_but_never_safety(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        head = await provider(env, codes)
        end = utcnow().date() - timedelta(days=2)
        payload = body("full", dict(catalog.PLANS["full"]), end_date=end.isoformat())
        assert (await env.client.put(f"{P}/features", json=payload, headers=head)).status_code == 200
        async with env.factory() as session:
            now = (await features.current(session)).levels
            assert (now["reports"], now["zones"]) == ("off", "view")
            assert (now["blocked"], now["ppe"], now["telegram"]) == ("edit", "edit", "edit")

    run(fresh_db, scenario)


def test_user_limit(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        owner = await person(env)
        head = await provider(env, codes)
        payload = body("basic", dict(catalog.PLANS["basic"]), users=1)
        assert (await env.client.put(f"{P}/features", json=payload, headers=head)).status_code == 200
        new = {"username": "second", "password": PASSWORD, "role": "Viewer"}
        assert (await env.client.post("/api/v1/users", json=new, headers=owner)).status_code == 409

    run(fresh_db, scenario)


def test_keys_are_encrypted_and_never_come_back(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        head = await provider(env, codes)
        value = "made-up-key-for-a-test-9876"
        r = await env.client.put(f"{P}/accounts/ai_key", json={"value": value}, headers=head)
        assert r.status_code == 200
        reply = (await env.client.get(f"{P}/state", headers=head)).text
        assert value not in reply and "9876" in reply
        async with env.factory() as session:
            stored = await session.scalar(text("SELECT value FROM site_secrets"))
            assert value.encode() not in bytes(stored)
            logged = await session.scalars(text("SELECT coalesce(new_value::text, '') FROM audit_log"))
            assert not any(value in row for row in logged)
            key = await accounts.ai_key(session)
            assert key is not None and key.get_secret_value() == value

    run(fresh_db, scenario)


def test_new_password_keeps_the_list_and_ends_sessions(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        head = await provider(env, codes)
        change = {"password": SECRET_PASSWORD, "new_password": "another long pass"}
        assert (await env.client.post(f"{P}/password", json=change, headers=head)).status_code == 200
        assert (await env.client.get(f"{P}/state", headers=head)).status_code == 404
        async with env.factory() as session:
            assert (await features.current(session)).plan == "basic"
        assert (await sign_in(env, codes.now(1), "another long pass")).status_code == 200

    run(fresh_db, scenario)


def test_reset_needs_the_recovery_code(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        codes = await set_up(env)
        async with env.factory() as session:
            with pytest.raises(Exception, match="not right"):
                await service.reset(session, "AAAAA-AAAAA-AAAAA-AAAAA", "another long pass")
            secret, _, _ = await service.reset(session, codes.recovery, "another long pass")
            await session.commit()
            assert (await features.current(session)).plan == "basic"
        assert (await sign_in(env, Codes(secret, "").now(), "another long pass")).status_code == 200

    run(fresh_db, scenario)


def test_only_one_provider_and_a_deleted_account_row_opens_nothing(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        await set_up(env)
        async with env.factory() as session:
            with pytest.raises(Exception, match="already"):
                await service.set_up(session, "second", SECRET_PASSWORD, keep_all=False)
            await session.rollback()
            await session.execute(update(User).where(User.username == NAME).values(is_active=False))
            assert await features.is_managed(session)

    run(fresh_db, scenario)

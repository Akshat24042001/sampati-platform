"""Login, lockout, refresh, logout, permissions and the audit trail of failed logins."""

from __future__ import annotations

import asyncio

from backend.app.core import registry, security
from backend.app.modules.access.permissions import ADMIN, ALL_PERMISSIONS, OWNER, VIEWER
from backend.tests.appclient import PASSWORD, Env, run

AUDIT_URL = "/api/v1/logs/audit"
REFRESH_URL = "/api/v1/auth/refresh"
LOCKOUT_ATTEMPTS = int(registry.default_of("access.lockout_attempts") or 0)
TOKEN_MINUTES = int(registry.default_of("access.token_minutes") or 0)


def bearer(token: str | None) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


def test_login_sets_httponly_cookie_and_me_works(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        name = await env.make_user(OWNER)
        r = await env.client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
        assert r.status_code == 200
        body = r.json()
        assert body["error"] is None
        assert set(body["data"]["user"]["permissions"]) == ALL_PERMISSIONS
        cookie = r.headers["set-cookie"].lower()
        for part in ("httponly", "secure", "samesite=strict", "path=/api/v1/auth"):
            assert part in cookie
        me = await env.client.get("/api/v1/auth/me", headers=bearer(body["data"]["access_token"]))
        assert me.json()["data"]["username"] == name
        assert (await env.client.get("/api/v1/auth/me")).status_code == 401

    run(migrated_db, scenario)


def test_wrong_password_is_audited_without_the_password(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await env.make_user(ADMIN)
        owner = await env.make_user(OWNER)
        bad = "not-the-password-xyz"
        status, _ = await env.login(admin, bad)
        assert status == 401
        r = await env.client.post("/api/v1/auth/login", json={"username": "nobody-here", "password": bad})
        assert r.status_code == 401
        assert r.json()["error"] == "Wrong username or password."
        _, token = await env.login(owner)
        audit = await env.client.get(AUDIT_URL, params={"action": "auth.login_failed"}, headers=bearer(token))
        assert audit.status_code == 200
        text = audit.text
        assert admin in text
        assert "nobody-here" in text
        assert bad not in text

    run(migrated_db, scenario)


def test_lockout_after_repeated_failures(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        name = await env.make_user(VIEWER)
        for _ in range(LOCKOUT_ATTEMPTS):
            status, _ = await env.login(name, "wrong-password-123")
            assert status == 401
        status, token = await env.login(name)
        assert status == 429
        assert token is None

    run(migrated_db, scenario)


def test_refresh_rotates_and_reuse_ends_all_sessions(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        name = await env.make_user(VIEWER)
        login = await env.client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
        old_cookie = login.cookies["sampati_refresh"]
        first = await env.client.post(REFRESH_URL)
        assert first.status_code == 200
        new_cookie = first.cookies["sampati_refresh"]
        assert new_cookie != old_cookie
        owner = await env.make_user(OWNER)
        _, owner_token = await env.login(owner)
        text = (await env.client.get(AUDIT_URL, headers=bearer(owner_token), params={"page_size": 100})).text
        assert "auth.session_revoke" in text and "auth.session_create" in text
        assert old_cookie not in text and new_cookie not in text
        me = await env.client.get("/api/v1/auth/me", headers=bearer(first.json()["data"]["access_token"]))
        assert me.status_code == 200
        env.client.cookies.clear()
        env.client.cookies.set("sampati_refresh", old_cookie, domain="test", path="/api/v1/auth")
        assert (await env.client.post(REFRESH_URL)).status_code == 401
        env.client.cookies.clear()
        env.client.cookies.set("sampati_refresh", new_cookie, domain="test", path="/api/v1/auth")
        assert (await env.client.post(REFRESH_URL)).status_code == 401

    run(migrated_db, scenario)


def test_parallel_wrong_logins_still_lock_the_account(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        name = await env.make_user(VIEWER)
        tries = LOCKOUT_ATTEMPTS * 3
        codes = await asyncio.gather(*(env.login(name, "wrong-password-123") for _ in range(tries)))
        assert all(status in (401, 429) for status, _ in codes)
        assert (await env.login(name))[0] == 429  # even the right password is refused

    run(migrated_db, scenario)


def test_logout_ends_the_session(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        name = await env.make_user(VIEWER)
        login = await env.client.post("/api/v1/auth/login", json={"username": name, "password": PASSWORD})
        token = login.json()["data"]["access_token"]
        assert (await env.client.post("/api/v1/auth/logout")).status_code == 200
        assert (await env.client.post(REFRESH_URL)).status_code == 401
        assert (await env.client.get("/api/v1/auth/me", headers=bearer(token))).status_code == 401

    run(migrated_db, scenario)


def test_viewer_gets_403_on_admin_endpoint_admin_gets_200(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        _, viewer = await env.login(await env.make_user(VIEWER))
        _, admin = await env.login(await env.make_user(ADMIN))
        assert (await env.client.get(AUDIT_URL)).status_code == 401
        denied = await env.client.get(AUDIT_URL, headers=bearer(viewer))
        assert denied.status_code == 403
        assert denied.json() == {"data": None, "error": "You do not have permission to do this."}
        assert (await env.client.get(AUDIT_URL, headers=bearer(admin))).status_code == 200

    run(migrated_db, scenario)


def test_expired_access_token_is_rejected() -> None:
    import uuid
    from datetime import timedelta

    old = security.utcnow() - timedelta(minutes=TOKEN_MINUTES + 1)
    token = security.create_access_token(uuid.uuid4(), uuid.uuid4(), TOKEN_MINUTES, now=old)
    try:
        security.decode_access_token(token)
    except security.TokenError:
        return
    raise AssertionError("expired token was accepted")

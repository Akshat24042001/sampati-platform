"""The API app serves the built UI when asked to (D29). No database needed."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.static_ui import mount_ui, resolve
from backend.app.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("home", encoding="utf-8")
    (tmp_path / "404.html").write_text("lost", encoding="utf-8")
    for page in ("login", "today", "incidents", "settings", "live", "brand-new-screen"):
        (tmp_path / page).mkdir()
        (tmp_path / page / "index.html").write_text(page, encoding="utf-8")
    (tmp_path / "_next").mkdir()
    (tmp_path / "_next" / "app.js").write_text("js", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("no", encoding="utf-8")
    app = create_app()
    mount_ui(app, tmp_path)
    return TestClient(app)


@pytest.mark.parametrize(
    "path, body",
    [
        ("/", "home"),
        ("/login", "login"),
        ("/today", "today"),
        ("/incidents/", "incidents"),
        ("/settings", "settings"),
        ("/live/", "live"),
        ("/brand-new-screen", "brand-new-screen"),  # any built page is served, no list to keep
        ("/_next/app.js", "js"),
    ],
)
def test_pages_and_assets(client: TestClient, path: str, body: str) -> None:
    reply = client.get(path)
    assert reply.status_code == 200
    assert reply.text == body


def test_api_wins_over_ui(client: TestClient) -> None:
    assert client.get("/api/v1/health").json() == {"data": {"status": "ok"}, "error": None}
    missing = client.get("/api/v1/nothing-here")
    assert missing.status_code == 404
    assert "lost" not in missing.text


def test_unknown_page_is_404_and_cannot_leave_folder(client: TestClient) -> None:
    assert client.get("/nope").status_code == 404
    assert client.get("/nope").text == "lost"
    assert client.get("/..%2Fsecret.txt").text != "no"
    assert client.get("/%2e%2e/secret.txt").text != "no"


def test_ui_off_by_default() -> None:
    assert TestClient(create_app()).get("/today").status_code == 404


def test_every_built_screen_is_served() -> None:
    """Guards against a screen that builds but cannot be opened by its address."""
    from backend.app.core.static_ui import DEFAULT_UI_DIR, resolve

    if not (DEFAULT_UI_DIR / "index.html").is_file():
        pytest.skip("frontend/out is not built")
    pages = [d.name for d in DEFAULT_UI_DIR.iterdir() if (d / "index.html").is_file()]
    assert "live" in pages
    for page in pages:
        assert resolve(DEFAULT_UI_DIR, f"/{page}/") == (DEFAULT_UI_DIR / page / "index.html").resolve()


def test_head_checks_a_page_without_error(client: TestClient) -> None:
    # The screens check each menu page with HEAD before opening it.
    assert client.head("/live/").status_code == 200
    assert client.head("/nope").status_code == 404


def test_page_preload_file_is_found(tmp_path: Path) -> None:
    (tmp_path / "zones" / "__next.zones").mkdir(parents=True)
    (tmp_path / "zones" / "__next.zones" / "__PAGE__.txt").write_text("data", encoding="utf-8")
    found = resolve(tmp_path, "/zones/__next.zones.__PAGE__.txt")
    assert found == (tmp_path / "zones" / "__next.zones" / "__PAGE__.txt").resolve()

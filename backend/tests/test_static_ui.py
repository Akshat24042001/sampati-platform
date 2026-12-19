"""The API app serves the built UI when asked to (D29). No database needed."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.static_ui import mount_ui
from backend.app.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("home", encoding="utf-8")
    (tmp_path / "404.html").write_text("lost", encoding="utf-8")
    for page in ("login", "today", "incidents", "settings"):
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

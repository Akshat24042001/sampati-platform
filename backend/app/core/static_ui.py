"""Serve the built static UI (`frontend/out`) from the API app when SAMPATI_SERVE_UI=1 (D29).

Local runs and the e2e test use one origin. Caddy replaces this at P7-01.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

from backend.app.core.config import ROOT_DIR

DEFAULT_UI_DIR = ROOT_DIR / "frontend" / "out"
API_PREFIX = "api/"
# Exported pages. Anything else that is not a file gets the 404 page.
PAGES = {"", "login", "today", "incidents", "settings", "cameras"}


def resolve(ui_dir: Path, request_path: str) -> Path | None:
    """The file for a request path, or None. Never leaves `ui_dir`."""
    rel = request_path.strip("/")
    root = ui_dir.resolve()
    candidates = [root / rel] if rel else []
    if rel in PAGES:
        candidates.insert(0, root / rel / "index.html" if rel else root / "index.html")
    for item in candidates:
        resolved = item.resolve()
        if resolved.is_file() and resolved.is_relative_to(root):
            return resolved
    return None


def mount_ui(app: FastAPI, ui_dir: Path = DEFAULT_UI_DIR) -> None:
    """Add a catch-all GET after the API routes, so `/api/v1` always wins."""

    @app.get("/{request_path:path}", include_in_schema=False)
    async def ui(request_path: str) -> Response:
        if request_path.startswith(API_PREFIX):
            raise HTTPException(status_code=404)
        found = resolve(ui_dir, request_path)
        if found is not None:
            return FileResponse(found)
        page_404 = ui_dir / "404.html"
        if page_404.is_file():
            return FileResponse(page_404, status_code=404)
        raise HTTPException(status_code=404)

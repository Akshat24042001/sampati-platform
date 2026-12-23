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
# Every exported page is a folder with index.html; a new screen needs no change here.
# Anything else that is not a file gets the 404 page.
PAGE_FILE = "index.html"
# The screens pre-load a page's data as `__next.zones.__PAGE__.txt`; the build saves it as
# `__next.zones/__PAGE__.txt`.
PRELOAD_NAME = ".__PAGE__.txt"
PRELOAD_FILE = "/__PAGE__.txt"


def resolve(ui_dir: Path, request_path: str) -> Path | None:
    """The file for a request path, or None. Never leaves `ui_dir`."""
    rel = request_path.strip("/")
    root = ui_dir.resolve()
    candidates = [root / rel / PAGE_FILE, root / rel] if rel else [root / PAGE_FILE]
    if rel.endswith(PRELOAD_NAME):
        candidates.append(root / (rel.removesuffix(PRELOAD_NAME) + PRELOAD_FILE))
    for item in candidates:
        resolved = item.resolve()
        if resolved.is_file() and resolved.is_relative_to(root):
            return resolved
    return None


def mount_ui(app: FastAPI, ui_dir: Path = DEFAULT_UI_DIR) -> None:
    """Add a catch-all GET after the API routes, so `/api/v1` always wins.

    HEAD is allowed too: the screens check each menu page with HEAD before opening it."""

    @app.api_route("/{request_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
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

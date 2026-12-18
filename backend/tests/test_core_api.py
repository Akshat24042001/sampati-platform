"""Envelope for 200, 404, 422, 500 and one correlation id across a request's log lines."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from backend.app.core.errors import NotFoundError
from backend.app.core.logging import CORRELATION_HEADER
from backend.app.core.paging import PageParams, make_page, page_params
from backend.app.main import API_PREFIX, create_app

probe = APIRouter(prefix=f"{API_PREFIX}/probe")


@probe.get("/boom")
async def boom() -> None:
    raise RuntimeError("secret internal detail")


@probe.get("/missing")
async def missing() -> None:
    raise NotFoundError("Camera not found.")


@probe.get("/number")
async def number(n: int) -> dict[str, int]:
    logging.getLogger("sampati.test").info("inside handler")
    return {"n": n}


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    app.include_router(probe)
    return TestClient(app)


def test_health_200(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"data": {"status": "ok"}, "error": None}


def test_unknown_route_404(client: TestClient) -> None:
    r = client.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json() == {"data": None, "error": "Not found."}


def test_app_error_uses_own_status_and_message(client: TestClient) -> None:
    r = client.get("/api/v1/probe/missing")
    assert r.status_code == 404
    assert r.json() == {"data": None, "error": "Camera not found."}


def test_validation_422(client: TestClient) -> None:
    r = client.get("/api/v1/probe/number", params={"n": "abc"})
    body = r.json()
    assert r.status_code == 422
    assert body["data"] is None
    assert body["error"].startswith("n:")


def test_unhandled_500_hides_detail(client: TestClient) -> None:
    r = client.get("/api/v1/probe/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["data"] is None
    assert "secret" not in body["error"]
    assert CORRELATION_HEADER in r.headers


def test_one_id_across_log_lines(client: TestClient) -> None:
    from backend.app.core.logging import JsonFormatter

    lines: list[dict[str, str]] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(json.loads(JsonFormatter().format(record)))

    handler = Collect()
    handler.addFilter(lambda rec: rec.name.startswith("sampati."))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    try:
        r = client.get("/api/v1/probe/number", params={"n": 1})
    finally:
        logging.getLogger().removeHandler(handler)
    cid = r.headers[CORRELATION_HEADER]
    assert len(lines) == 3
    assert {line["correlation_id"] for line in lines} == {cid}
    other = client.get("/api/v1/health").headers[CORRELATION_HEADER]
    assert other != cid


def test_paging_helper() -> None:
    params = page_params(page=3, page_size=10)
    assert (params.offset, params.limit) == (20, 10)
    page = make_page([1, 2], total=22, params=PageParams(page=3, page_size=10))
    assert page.model_dump() == {"items": [1, 2], "total": 22, "page": 3, "page_size": 10}

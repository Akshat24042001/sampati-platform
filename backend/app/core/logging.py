"""JSON logs with one correlation id per request."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import uuid
from datetime import UTC, datetime

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.core.errors import server_error_response
from contracts.redact import install as install_redaction

CORRELATION_HEADER = "x-correlation-id"
correlation_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "correlation_id", default=None
)
access_logger = logging.getLogger("sampati.access")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": correlation_id_var.get(),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def _drop_all(record: logging.LogRecord) -> bool:
    return False


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    install_redaction(root)
    # Telegram puts the bot token in the URL path, and these loggers print the URL (D39).
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # uvicorn's access log prints the full URL, and /live carries the token in its query string.
    # Our own middleware logs the path without the query.
    # uvicorn resets handlers and "disabled" when it starts, but keeps filters, so drop records here too.
    uv = logging.getLogger("uvicorn.access")
    uv.handlers = []
    uv.propagate = False
    uv.disabled = True
    uv.addFilter(_drop_all)


class CorrelationMiddleware:
    """Pure ASGI middleware: sets the id, logs the request, turns crashes into a 500 reply."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        cid = uuid.uuid4().hex
        token = correlation_id_var.set(cid)
        status_code = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message.setdefault("headers", []).append((CORRELATION_HEADER.encode(), cid.encode()))
            await send(message)

        try:
            access_logger.info("request start %s %s", scope["method"], scope["path"])
            try:
                await self.app(scope, receive, send_with_id)
            except Exception:
                access_logger.exception("unhandled error")
                await server_error_response()(scope, receive, send_with_id)
            access_logger.info("request end %s %s %d", scope["method"], scope["path"], status_code)
        finally:
            correlation_id_var.reset(token)

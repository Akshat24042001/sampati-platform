"""Mask `scheme://user:pass@` in any text, and a logging filter that does it (blueprint 6.1)."""

from __future__ import annotations

import logging
import re

_CREDENTIALS = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*://)[^\s/@]*@")
MASK = "***"


def redact(text: str) -> str:
    """`rtsp://user:pass@host/x` becomes `rtsp://***@host/x`."""
    return _CREDENTIALS.sub(lambda m: f"{m.group(1)}{MASK}@", text)


def _clean(value: object) -> object:
    return redact(value) if isinstance(value, str) else value


class RedactFilter(logging.Filter):
    """Masks credentials in the message and in its arguments. Always lets the record through."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _clean(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_clean(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: _clean(v) for k, v in record.args.items()}
        return True


def install(logger: logging.Logger | None = None) -> None:
    """Add the filter to every handler of `logger` (the root logger by default)."""
    for handler in (logger or logging.getLogger()).handlers:
        if not any(isinstance(f, RedactFilter) for f in handler.filters):
            handler.addFilter(RedactFilter())

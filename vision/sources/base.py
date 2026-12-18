"""Video source interface, frame type, URL redaction and rate sampler."""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import TracebackType
from typing import Protocol, Self

import numpy as np
from numpy.typing import NDArray

from contracts.vision import FrameMeta

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")


@dataclass(frozen=True, slots=True)
class Frame:
    """One decoded frame: metadata plus an H x W x 3 uint8 RGB image."""

    meta: FrameMeta
    image: NDArray[np.uint8]


class SourceError(Exception):
    """Source failure. The message must never contain a password."""


def redact_url(url: str) -> str:
    """Replace the password in scheme://user:pass@host with ***. Other URLs pass through.

    The last "@" ends the user info, so a password holding "@", ":" or "/" is still hidden. This
    errs on the side of hiding too much, never too little.
    """
    scheme = _SCHEME.match(url)
    if scheme is None:
        return url
    at = url.rfind("@")
    if at < scheme.end():
        return url
    userinfo = url[scheme.end() : at]
    if ":" not in userinfo:
        return url
    user = userinfo.split(":", 1)[0]
    return f"{url[: scheme.end()]}{user}:***{url[at:]}"


class VideoSource(Protocol):
    """Yields frames. read() returns None when frames are over or the stream is lost."""

    def open(self) -> None: ...

    def read(self) -> Frame | None: ...

    def close(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

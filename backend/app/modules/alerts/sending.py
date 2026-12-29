"""What every alert app has in common: one `send`, one result."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

ERROR_LIMIT = 200
HTTP_OK = 200
HTTP_TOO_MANY = 429
SERVER_ERROR_MIN = 500


@dataclass(frozen=True)
class SendResult:
    ok: bool
    error: str | None = None
    network: bool = False  # nothing reached the app: stop this round and try later
    status: int = 0

    @property
    def retryable(self) -> bool:
        return self.status == HTTP_TOO_MANY or self.status >= SERVER_ERROR_MIN


class Sender(Protocol):
    async def send(self, text: str, photo: Path | None = None) -> SendResult: ...

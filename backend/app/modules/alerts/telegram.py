"""Telegram Bot API calls. The token sits in the URL path, so it is never logged or returned (D39)."""

from __future__ import annotations

import logging
import ssl
from dataclasses import dataclass
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"
ERROR_LIMIT = 200
HTTP_OK = 200
HTTP_TOO_MANY = 429
SERVER_ERROR_MIN = 500


@dataclass(frozen=True)
class SendResult:
    ok: bool
    error: str | None = None
    network: bool = False  # nothing reached Telegram: stop this round and try later
    status: int = 0


class TelegramClient:
    def __init__(
        self,
        token: str,
        chat_id: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token
        self._chat_id = chat_id
        self._timeout = timeout
        self._transport = transport

    def _clean(self, text: str) -> str:
        return text.replace(self._token, "***")[:ERROR_LIMIT]

    async def _call(self, http: httpx.AsyncClient, method: str, **kwargs: object) -> SendResult:
        url = f"{API_BASE}/bot{self._token}/{method}"
        try:
            reply = await http.post(url, **kwargs)  # type: ignore[arg-type]
        except httpx.HTTPError as exc:
            # Only the class name: the message of an httpx error can hold the URL, so the token.
            return SendResult(False, f"network error ({type(exc).__name__})", network=True)
        if reply.status_code == HTTP_OK:
            return SendResult(True)
        try:
            description = str(reply.json().get("description", ""))
        except ValueError:
            description = ""
        return SendResult(
            False,
            self._clean(f"Telegram answered {reply.status_code}: {description}"),
            status=reply.status_code,
        )

    async def send(self, text: str, photo: Path | None = None) -> SendResult:
        """Photo with the text as caption; plain message when there is no photo or Telegram refuses it."""
        base = {"chat_id": self._chat_id, "parse_mode": "HTML"}
        async with httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
            verify=ssl.create_default_context(),  # system store, see D39
        ) as http:
            if photo is not None:
                try:
                    data = photo.read_bytes()
                except OSError:
                    data = b""
                if data:
                    files = {"photo": (photo.name, data, "image/jpeg")}
                    result = await self._call(http, "sendPhoto", data={**base, "caption": text}, files=files)
                    if result.ok or result.network or self._retryable(result):
                        return result
                    logger.warning("telegram refused the photo, sending the text only")
            return await self._call(http, "sendMessage", json={**base, "text": text})

    @staticmethod
    def _retryable(result: SendResult) -> bool:
        return result.status == HTTP_TOO_MANY or result.status >= SERVER_ERROR_MIN

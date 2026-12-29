"""WhatsApp Business Cloud API calls (D63). Official API only.

An alert is a business-initiated message, so WhatsApp takes it only as an approved template: a picture on
top and two text values in the body. The token goes in a header and is never logged or returned.
"""

from __future__ import annotations

import logging
import re
import ssl
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Any

import httpx

from backend.app.modules.alerts.sending import ERROR_LIMIT, HTTP_OK, SendResult

logger = logging.getLogger(__name__)

API_BASE = "https://graph.facebook.com/v27.0"
CARD = Path(__file__).parent / "assets" / "sampati-card.png"  # shown when an alert has no picture
# A filled-in body may have 1024 characters; the fixed words of the template need the rest.
TITLE_LIMIT = 300
DETAIL_LIMIT = 550
SEPARATOR = " | "
LINK_START = "http"


@dataclass(frozen=True)
class Account:
    token: str
    phone_number_id: str
    template: str
    language: str


def _cut(text: str, limit: int) -> tuple[str, str]:
    """The text up to the last whole word inside the limit, and what is left over."""
    if len(text) <= limit:
        return text, ""
    head = text[:limit].rsplit(" ", 1)[0]
    return head, text[len(head) :].strip()


def template_values(text: str) -> tuple[str, str]:
    """An alert text as the two template values: first line, and the rest on one line, link last.

    Template values are sent as single lines, without the Telegram bold marks.
    """
    plain = unescape(re.sub(r"</?b>", "", text))
    lines = [line for line in (" ".join(raw.split()) for raw in plain.split("\n")) if line]
    link = lines.pop() if len(lines) > 1 and lines[-1].startswith(LINK_START) else ""
    title, left_over = _cut(lines[0], TITLE_LIMIT)
    detail, dropped = _cut(SEPARATOR.join(p for p in (left_over, *lines[1:]) if p), DETAIL_LIMIT)
    detail = f"{detail}…" if dropped else detail
    return title, SEPARATOR.join(p for p in (detail, link) if p) or "-"  # an empty value is refused


class WhatsAppClient:
    """Sends to one phone number."""

    def __init__(
        self,
        account: Account,
        to: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._account = account
        self._to = to
        self._timeout = timeout
        self._transport = transport

    def _clean(self, text: str) -> str:
        for secret in (self._account.token, self._to, self._to.lstrip("+")):
            text = text.replace(secret, "***")
        return text[:ERROR_LIMIT]

    async def _call(
        self, http: httpx.AsyncClient, path: str, **kwargs: Any
    ) -> tuple[SendResult, dict[str, Any]]:
        try:
            reply = await http.post(f"{API_BASE}/{self._account.phone_number_id}/{path}", **kwargs)
        except httpx.HTTPError as exc:
            return SendResult(False, f"network error ({type(exc).__name__})", network=True), {}
        try:
            body = reply.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        if reply.status_code == HTTP_OK:
            return SendResult(True), body
        error = body.get("error")
        error = error if isinstance(error, dict) else {}
        data = error.get("error_data")
        details = data.get("details") if isinstance(data, dict) else None
        reason = ". ".join(str(p) for p in (error.get("message"), details) if p)
        text = self._clean(f"WhatsApp answered {reply.status_code}: {reason}")
        return SendResult(False, text, status=reply.status_code), body

    async def _upload(self, http: httpx.AsyncClient, picture: Path) -> tuple[SendResult, str]:
        try:
            data = picture.read_bytes()
        except OSError:
            return SendResult(False, "the picture could not be read"), ""
        kind = "image/png" if picture.suffix == ".png" else "image/jpeg"
        result, body = await self._call(
            http,
            "media",
            data={"messaging_product": "whatsapp", "type": kind},
            files={"file": (picture.name, data, kind)},
        )
        media = str(body.get("id") or "")
        if result.ok and not media:
            return SendResult(False, "WhatsApp did not take the picture"), ""
        return result, media

    def _message(self, text: str, media: str) -> dict[str, Any]:
        values = [{"type": "text", "text": value} for value in template_values(text)]
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": self._to,
            "type": "template",
            "template": {
                "name": self._account.template,
                "language": {"code": self._account.language},
                "components": [
                    {"type": "header", "parameters": [{"type": "image", "image": {"id": media}}]},
                    {"type": "body", "parameters": values},
                ],
            },
        }

    async def send(self, text: str, photo: Path | None = None) -> SendResult:
        """The alert picture on top, or the Sampati card when there is none or WhatsApp refuses it."""
        async with httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
            headers={"Authorization": f"Bearer {self._account.token}"},
            verify=ssl.create_default_context(),  # system store, see D39
        ) as http:
            result, media = await self._upload(http, photo or CARD)
            if photo is not None and not (result.ok or result.network or result.retryable):
                logger.warning("whatsapp refused the picture, sending the Sampati card")
                result, media = await self._upload(http, CARD)
            if not result.ok:
                return result
            result, _ = await self._call(http, "messages", json=self._message(text, media))
            return result

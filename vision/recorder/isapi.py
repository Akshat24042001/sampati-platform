"""Hikvision ISAPI, read only: which channel is which camera, and which times are recorded.

Checked on the office recorder (Prama PT-NR2A08-Q2, V4.30.216, 24 December 2026). It writes its own
local time with a "Z" at the end, as if it were UTC, both here and in playback addresses (D53).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

from vision.catchup.plan import Span
from vision.recorder.rtsp import Login
from vision.sources.base import SourceError

STAMP = "%Y-%m-%dT%H:%M:%SZ"
PAGE = 40
_LIVE_PATH = re.compile(r"/Streaming/(?:Channels|tracks)/(\d+)\d\d\b", re.IGNORECASE)
_CHANNEL = re.compile(r"<InputProxyChannel\b.*?</InputProxyChannel>", re.DOTALL)
_ID = re.compile(r"<id>(\d+)</id>")
_ADDRESS = re.compile(r"<ipAddress>([^<]+)</ipAddress>")
_NOW = re.compile(r"<localTime>([^<]+)</localTime>")
_ITEM = re.compile(r"<startTime>([^<]+)</startTime>\s*<endTime>([^<]+)</endTime>")


@dataclass(frozen=True, slots=True)
class RecorderClock:
    """`zone`: its local time minus UTC. `ahead`: how far its clock is ahead of this PC."""

    zone: timedelta
    ahead: timedelta

    def local(self, moment: datetime) -> datetime:
        """What the recorder writes for this moment (its local time, marked as UTC)."""
        return moment.astimezone(UTC) + self.zone + self.ahead

    def real(self, written: datetime) -> datetime:
        return written - self.zone - self.ahead


def read_clock(xml: str, now: datetime) -> RecorderClock:
    found = _NOW.search(xml)
    shown = datetime.fromisoformat(found.group(1).strip()) if found else None
    zone = None if shown is None else shown.utcoffset()
    if shown is None or zone is None:  # guessing could put every alert hours off
        raise SourceError("the recorder did not tell its time zone")
    return RecorderClock(zone, shown - now)


def channels_by_address(xml: str) -> dict[str, int]:
    """Camera address to recorder channel number."""
    out: dict[str, int] = {}
    for block in _CHANNEL.findall(xml):
        number, address = _ID.search(block), _ADDRESS.search(block)
        if number and address:
            out[address.group(1).strip()] = int(number.group(1))
    return out


def channel_in(path: str) -> int | None:
    """The channel in a recorder's live path: `/Streaming/Channels/302` is channel 3, light stream."""
    found = _LIVE_PATH.search(path)
    return int(found.group(1)) if found else None


def recorded_spans(xml: str) -> list[Span]:
    def moment(text: str) -> datetime:
        found = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        return found if found.tzinfo else found.replace(tzinfo=UTC)

    return [Span(moment(a), moment(b)) for a, b in _ITEM.findall(xml)]


def search_body(track: int, start: datetime, end: datetime, position: int) -> str:
    # "searchResultPostion" is spelled this way in Hikvision's own interface.
    return (
        f"<CMSearchDescription><searchID>{uuid.uuid4()}</searchID>"
        f"<trackList><trackID>{track}</trackID></trackList>"
        f"<timeSpanList><timeSpan><startTime>{start.astimezone(UTC).strftime(STAMP)}</startTime>"
        f"<endTime>{end.astimezone(UTC).strftime(STAMP)}</endTime></timeSpan></timeSpanList>"
        f"<maxResults>{PAGE}</maxResults><searchResultPostion>{position}</searchResultPostion>"
        "<metadataList><metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor>"
        "</metadataList></CMSearchDescription>"
    )


class RecorderApi:
    def __init__(
        self, host: str, login: Login, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._client = httpx.Client(
            base_url=f"http://{host}/ISAPI",
            auth=httpx.DigestAuth(login.user, login.password),
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _text(self, method: str, path: str, body: str | None = None) -> str:
        try:
            reply = self._client.request(method, path, content=body)
        except httpx.HTTPError as exc:
            raise SourceError(f"the recorder did not answer ({type(exc).__name__})") from None
        if reply.status_code == 401:
            raise SourceError("the recorder refused the login")
        if reply.status_code != 200:
            raise SourceError(f"the recorder answered {reply.status_code}")
        return reply.text

    def clock(self) -> RecorderClock:
        return read_clock(self._text("GET", "/System/time"), datetime.now(UTC))

    def channels(self) -> dict[str, int]:
        return channels_by_address(self._text("GET", "/ContentMgmt/InputProxy/channels"))

    def spans(self, track: int, start: datetime, end: datetime) -> list[Span]:
        out: list[Span] = []
        while True:
            page = recorded_spans(
                self._text("POST", "/ContentMgmt/search", search_body(track, start, end, len(out)))
            )
            out += page
            if len(page) < PAGE:
                return sorted(out, key=lambda s: s.start)

"""A small RTSP client for replay, because FFmpeg cannot send the ONVIF replay headers.

`Scale: 16.000` is the fastest the office recorder gives (15 to 16 times real time, all frames; 32 is
refused). For others, ONVIF Streaming Specification 18.06, 6.5: `Rate-Control: no` sends as fast as the
network carries it and `Frames: intra/<ms>` sends key frames only. RTP comes inside the RTSP connection
(TCP). At 16x the recorder drops data when the reader is slow, even in the middle of a packet, so read
quickly and decode afterwards. Blocking; run it in a thread. Addresses and logins are never logged.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import re
import secrets
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Self
from urllib.parse import urljoin

from vision.recorder.depay import START, AccessUnit, Depacketizer, is_key, parse_rtp
from vision.sources.base import SourceError

CLOCK = "%Y%m%dT%H%M%SZ"
READ_SIZE = 65536
MAX_REPLY = 1 << 20
RTP_CLOCK = 90_000
RTP_WRAP = 1 << 32
QUIET_END = 1.5  # seconds without data after everything asked for has come: the end
PACKET = re.compile(rb"\$[\x00\x01]..[\x80\x81\x90]", re.DOTALL)
WRONG_START = timedelta(seconds=60)
_AUTH_PART = re.compile(r'(\w+)="?([^",]+)"?')
CODECS = {"H264": "h264", "H265": "hevc"}


@dataclass(frozen=True, slots=True)
class Login:
    user: str
    password: str = field(repr=False)


class RecorderBusy(SourceError):
    """The recorder has no playback speed left (453): someone else is watching. Worth asking again."""


class RecorderRefused(SourceError):
    """The recorder does not accept this request. Asking again soon would not help."""


@dataclass(frozen=True, slots=True)
class Reply:
    code: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True, slots=True)
class Media:
    """The video part of the stream description: codec, address and the decoder's start data."""

    codec: str
    control: str
    setup: bytes


def _md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def digest(login: Login, challenge: str, method: str, uri: str) -> str:
    """Authorization header for a Digest or Basic challenge (RFC 2617)."""
    if challenge.lower().startswith("basic"):
        pair = base64.b64encode(f"{login.user}:{login.password}".encode()).decode()
        return f"Basic {pair}"
    part = dict(_AUTH_PART.findall(challenge))
    realm, nonce = part.get("realm", ""), part.get("nonce", "")
    first, second = _md5(f"{login.user}:{realm}:{login.password}"), _md5(f"{method}:{uri}")
    head = f'Digest username="{login.user}", realm="{realm}", nonce="{nonce}", uri="{uri}"'
    if "auth" in part.get("qop", ""):
        cnonce = secrets.token_hex(8)
        answer = _md5(f"{first}:{nonce}:00000001:{cnonce}:auth:{second}")
        return f'{head}, response="{answer}", qop=auth, nc=00000001, cnonce="{cnonce}"'
    return f'{head}, response="{_md5(f"{first}:{nonce}:{second}")}"'


def read_sdp(text: str, base: str) -> Media:
    """The first H.264 or H.265 video of the description."""
    video = re.split(r"^m=", text, flags=re.MULTILINE)
    for block in video[1:]:
        found = re.search(r"a=rtpmap:\d+ (H26[45])/", block, flags=re.IGNORECASE)
        if not block.startswith("video") or found is None:
            continue
        control = re.search(r"^a=control:(\S+)", block, flags=re.MULTILINE)
        sets = re.findall(r"sprop-(?:parameter-sets|vps|sps|pps)=([^;\s]+)", block)
        units = [base64.b64decode(u) for group in sets for u in group.split(",") if u]
        address = urljoin(base if base.endswith("/") else base + "/", control.group(1) if control else "")
        if control and control.group(1) == "*":
            address = base
        return Media(CODECS[found.group(1).upper()], address, b"".join(START + u for u in units))
    raise SourceError("the recorder sent no H.264 or H.265 video")


class ReplaySession:
    """One playback. Use as a context manager, then iterate `play`."""

    def __init__(self, host: str, port: int, url: str, login: Login, timeout: float) -> None:
        self._host, self._port, self._url = host, port, url
        self._login, self._timeout = login, timeout
        self._socket: socket.socket | None = None
        self._data = bytearray()
        self._cseq = 0
        self._challenge: str | None = None
        self._session: str | None = None
        self.media: Media | None = None
        self._damage = 0
        self.first: int | None = None  # time stamp of the first packet
        self.seconds = 0.0  # length of the video sent, by its own clock

    def __enter__(self) -> Self:
        try:
            self._socket = socket.create_connection((self._host, self._port), self._timeout)
            self._start()
        except OSError as exc:
            self._drop()
            raise SourceError(f"the recorder did not answer ({type(exc).__name__})") from None
        except SourceError:
            self._drop()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        if self._socket is not None and self._session is not None:
            with contextlib.suppress(OSError):
                self._send("TEARDOWN", self._url, {})
        self._drop()

    def _drop(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def _start(self) -> None:
        reply = self._ask("DESCRIBE", self._url, {"Accept": "application/sdp"})
        base = reply.headers.get("content-base") or self._url
        self.media = read_sdp(reply.body.decode("utf-8", "replace"), base)
        transport = {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1", "Require": "onvif-replay"}
        reply = self._ask("SETUP", self.media.control, transport, optional="Require")
        self._session = reply.headers.get("session", "").split(";")[0]

    def play(
        self, start: datetime, end: datetime, intra_ms: int | None, scale: int | None
    ) -> Iterator[AccessUnit]:
        """Pictures from start to end (UTC by the recorder's clock), at `scale` times real time.

        With a scale every picture comes. Without one the ONVIF way is used; then `intra_ms` asks for key
        frames only.
        """
        assert self.media is not None
        headers = {"Range": f"clock={start.strftime(CLOCK)}-{end.strftime(CLOCK)}"}
        if scale is not None:
            headers["Scale"] = f"{scale}.000"
        else:
            headers |= {"Rate-Control": "no", "Require": "onvif-replay"}
            if intra_ms is not None:
                headers["Frames"] = f"intra/{intra_ms}"
        reply = self._ask("PLAY", self._url, headers, optional="Require")
        self._check_start(reply, start)
        codec, wanted = self.media.codec, (end - start).total_seconds()
        keys_only = intra_ms is not None and scale is None
        waiting, damage = True, 0  # after lost data a decoder can only start again at a key frame
        for unit in self._units(Depacketizer(codec), wanted):
            if self._damage != damage:
                waiting, damage = True, self._damage
            key = is_key(codec, unit.data)
            if key or not (waiting or keys_only):
                waiting = False
                yield unit

    def _units(self, builder: Depacketizer, wanted: float) -> Iterator[AccessUnit]:
        """Every whole picture. Keeps `seconds`, the length sent so far by the RTP clock."""
        assert self._socket is not None
        try:
            while (raw := self._interleaved()) is not None:
                packet, lost = parse_rtp(raw), builder.lost
                if packet is None:
                    continue
                self.first = packet.timestamp if self.first is None else self.first
                self.seconds = ((packet.timestamp - self.first) % RTP_WRAP) / RTP_CLOCK
                if self.seconds >= wanted - 0.5:
                    self._socket.settimeout(QUIET_END)
                unit = builder.push(packet)
                self._damage += builder.lost - lost
                if unit is not None:
                    yield unit
        except TimeoutError:
            pass  # the office recorder goes quiet at the end instead of closing
        except OSError as exc:
            raise SourceError(f"the recorder stopped sending ({type(exc).__name__})") from None
        last = builder.flush()
        if last is not None:
            yield last

    @staticmethod
    def _check_start(reply: Reply, start: datetime) -> None:
        """The recorder says in UTC where it starts. Another time would give alerts a wrong time."""
        found = re.match(r"clock=(\d{8}T\d{6})", reply.headers.get("range", ""))
        if found is None:
            return
        given = datetime.strptime(found.group(1) + "Z", CLOCK).replace(tzinfo=UTC)
        if abs(given - start) > WRONG_START:
            raise RecorderRefused("the recorder plays another time than asked")

    def _send(self, method: str, uri: str, headers: dict[str, str]) -> None:
        assert self._socket is not None
        self._cseq += 1
        lines = [f"{method} {uri} RTSP/1.0", f"CSeq: {self._cseq}", "User-Agent: Sampati"]
        if self._session:
            lines.append(f"Session: {self._session}")
        if self._challenge is not None:
            lines.append(f"Authorization: {digest(self._login, self._challenge, method, uri)}")
        lines += [f"{k}: {v}" for k, v in headers.items()]
        self._socket.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())

    def _ask(self, method: str, uri: str, headers: dict[str, str], optional: str | None = None) -> Reply:
        """Send and check. The login goes once; a refusal stops there, so an account is never locked."""
        self._send(method, uri, headers)
        reply = self._reply()
        if reply.code == 401 and self._challenge is None:
            self._challenge = reply.headers.get("www-authenticate", "")
            self._send(method, uri, headers)
            reply = self._reply()
        if reply.code == 551 and optional in headers:  # "Option not supported": go on without it
            self._send(method, uri, {k: v for k, v in headers.items() if k != optional})
            reply = self._reply()
        if reply.code == 401:
            raise SourceError("the recorder refused the login")
        if reply.code == 453:
            raise RecorderBusy("the recorder is busy with another playback")
        if reply.code != 200:
            raise RecorderRefused(f"the recorder answered {reply.code} to {method}")
        return reply

    def _fill(self) -> bool:
        assert self._socket is not None
        chunk = self._socket.recv(READ_SIZE)
        self._data += chunk
        return bool(chunk)

    def _take(self, size: int) -> bytes:
        out = bytes(self._data[:size])
        del self._data[:size]
        return out

    def _reply(self) -> Reply:
        while (at := self._data.find(b"\r\n\r\n")) < 0 or self._data[:1] == b"$":
            if self._data[:1] == b"$" and len(self._data) >= 4:  # late video from before this request
                size = 4 + int.from_bytes(self._data[2:4], "big")
                if len(self._data) >= size:
                    self._take(size)
                    continue
            if len(self._data) > MAX_REPLY or not self._fill():
                raise SourceError("the recorder closed the connection")
        head = self._take(at + 4).decode("utf-8", "replace").split("\r\n")
        headers = {k.strip().lower(): v.strip() for k, _, v in (h.partition(":") for h in head[1:]) if v}
        size = int(headers.get("content-length", "0"))
        while len(self._data) < size:
            if not self._fill():
                raise SourceError("the recorder closed the connection")
        words = head[0].split()
        code = int(words[1]) if len(words) > 1 and words[1].isdigit() else 0
        return Reply(code, headers, self._take(size))

    def _find_packet(self) -> None:
        """Part of a packet is missing: go on at the next one that starts well."""
        self._damage += 1
        found = PACKET.search(self._data)
        # Without one, keep the last bytes: a packet may start there.
        self._take(found.start() if found else max(1, len(self._data) - 4))

    def _interleaved(self) -> bytes | None:
        """The next video packet, or None when the recorder ends the playback."""
        while True:
            while len(self._data) < 4:
                if not self._fill():
                    return None
            if self._data[:1] != b"$":
                if self._data.startswith(b"RTSP/"):  # a message in between, such as an end notice
                    self._reply()
                    continue
                self._find_packet()
                continue
            channel, size = self._data[1], int.from_bytes(self._data[2:4], "big")
            while len(self._data) < 4 + size:
                if not self._fill():
                    return None
            packet = self._take(4 + size)[4:]
            if channel == 0:
                return packet
            if channel == 1 and len(packet) > 1 and packet[1] == 203:  # RTCP BYE: the end
                return None

"""A tiny RTSP recorder on 127.0.0.1: digest login, replay headers, H.264 or H.265 in RTP over TCP."""

from __future__ import annotations

import re
import socket
import struct
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from vision.recorder.depay import NTP_EPOCH
from vision.recorder.rtsp import CLOCK, _md5

CHUNK = 1000
NONCE, REALM = "abc123", "recorder"


@dataclass(frozen=True)
class Shot:
    """One recorded picture: its NAL units, when it was taken, and if it is a key frame."""

    units: list[bytes]
    taken_at: datetime
    key: bool


def rtp(sequence: int, stamp: int, marker: bool, payload: bytes, taken_at: datetime | None) -> bytes:
    head = struct.pack(
        ">BBHII", 0x80 | (0x10 if taken_at else 0), 96 | (0x80 if marker else 0), sequence & 0xFFFF, stamp, 7
    )
    if taken_at is None:
        return head + payload
    since = taken_at - NTP_EPOCH
    whole = since // timedelta(seconds=1)
    part = (since - timedelta(seconds=whole)) // timedelta(microseconds=1) * 2**32 // 1_000_000
    return head + struct.pack(">HHIIBBH", 0xABAC, 3, whole, part, 0, 0, 0) + payload


def fragments(codec: str, unit: bytes) -> list[bytes]:
    """The unit as one packet, or cut up when it is long (FU-A and FU)."""
    if len(unit) <= CHUNK:
        return [unit]
    size = 1 if codec == "h264" else 2
    body = unit[size:]
    parts = [body[i : i + CHUNK] for i in range(0, len(body), CHUNK)]
    out: list[bytes] = []
    for i, part in enumerate(parts):
        edge = (0x80 if i == 0 else 0) | (0x40 if i == len(parts) - 1 else 0)
        if codec == "h264":
            out.append(bytes([(unit[0] & 0xE0) | 28, edge | (unit[0] & 0x1F)]) + part)
        else:
            out.append(bytes([(unit[0] & 0x81) | (49 << 1), unit[1], edge | ((unit[0] >> 1) & 0x3F)]) + part)
    return out


class FakeRecorder:
    def __init__(
        self,
        shots: Sequence[Shot],
        codec: str = "h264",
        *,
        user: str = "viewer",
        password: str = "p@ss/w:rd",
        send_time: bool = True,
        knows_replay: bool = True,
        max_scale: int | None = 16,
        busy: int = 0,
        plays_from: datetime | None = None,
        cut_at: float | None = None,
        stop_at: float | None = None,
    ) -> None:
        self._shots, self._codec = list(shots), codec
        self._user, self._password = user, password
        self._send_time, self._knows_replay = send_time, knows_replay
        self._max_scale, self._busy, self._plays_from = max_scale, busy, plays_from
        self._cut_at, self._stop_at = cut_at, stop_at
        self.requests: list[tuple[str, dict[str, str]]] = []
        self._server = socket.create_server(("127.0.0.1", 0))
        self.port = int(self._server.getsockname()[1])
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self) -> None:
        self._server.close()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            with conn:
                try:
                    self._talk(conn)
                except OSError:
                    continue

    def _allowed(self, method: str, headers: dict[str, str]) -> bool:
        part = dict(re.findall(r'(\w+)="([^"]*)"', headers.get("authorization", "")))
        first = _md5(f"{self._user}:{REALM}:{self._password}")
        want = _md5(f"{first}:{NONCE}:{_md5(method + ':' + part.get('uri', ''))}")
        return part.get("response") == want

    def _talk(self, conn: socket.socket) -> None:
        reader = conn.makefile("rb")
        while line := reader.readline():
            method, uri = line.decode().split()[:2]
            headers: dict[str, str] = {}
            while (row := reader.readline().decode().strip()) != "":
                key, _, value = row.partition(":")
                headers[key.lower()] = value.strip()
            self.requests.append((method, headers))
            self._answer(conn, method, uri, headers)
            if method in ("PLAY", "TEARDOWN") and self.requests[-1][1].get("played"):
                return

    def _answer(self, conn: socket.socket, method: str, uri: str, headers: dict[str, str]) -> None:
        def say(code: int, extra: str = "", body: str = "") -> None:
            size = f"Content-Length: {len(body)}\r\n" if body else ""
            conn.sendall(f"RTSP/1.0 {code} X\r\nCSeq: {headers['cseq']}\r\n{extra}{size}\r\n{body}".encode())

        if not self._allowed(method, headers):
            say(401, f'WWW-Authenticate: Digest realm="{REALM}", nonce="{NONCE}"\r\n')
        elif "require" in headers and not self._knows_replay:
            say(551, "Unsupported: onvif-replay\r\n")
        elif method == "DESCRIBE":
            name = "H264" if self._codec == "h264" else "H265"
            say(
                200,
                body=f"v=0\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 {name}/90000\r\na=control:trackID=1\r\n",
            )
        elif method == "PLAY" and self._busy > 0:
            self._busy -= 1
            say(453)
        elif method == "PLAY" and "scale" in headers and self._max_scale is None:
            say(400)
        elif method == "PLAY":
            given = headers["range"].removeprefix("clock=").split("-")[0]
            if self._plays_from is not None:
                given = self._plays_from.strftime(CLOCK)
            say(200, f"Range: clock={given}-\r\n")
            self._send_video(conn, headers)
            headers["played"] = "yes"
        else:
            say(200, "Session: 42;timeout=60\r\n")

    def _send_video(self, conn: socket.socket, headers: dict[str, str]) -> None:
        sequence = 65530  # wraps soon, as it does in real life
        only_keys = headers.get("frames", "").startswith("intra")
        first, last = (
            datetime.strptime(x, CLOCK).replace(tzinfo=UTC)
            for x in headers["range"].removeprefix("clock=").split("-")
        )
        # Like the office recorder: from the key frame at or before the start, up to the end.
        begin = max(s.taken_at for s in self._shots if s.key and s.taken_at <= first)
        chosen = [s for s in self._shots if begin <= s.taken_at < last]
        stop = None if self._stop_at is None else begin + timedelta(seconds=self._stop_at)
        self._stop_at = None  # only the first playback stops early
        for shot in chosen:
            if stop is not None and shot.taken_at >= stop:
                break
            if only_keys and not shot.key:
                continue
            stamp = int((shot.taken_at - begin).total_seconds() * 90_000)
            pieces = [p for unit in shot.units for p in fragments(self._codec, unit)]
            for i, piece in enumerate(pieces):
                taken = shot.taken_at if self._send_time and i == 0 else None
                packet = rtp(sequence, stamp, i == len(pieces) - 1, piece, taken)
                data = b"$\x00" + struct.pack(">H", len(packet)) + packet
                if self._cut_at is not None and (shot.taken_at - begin).total_seconds() >= self._cut_at:
                    data, self._cut_at = data[: len(data) // 3], None  # the rest never comes
                conn.sendall(data)
                sequence += 1
        conn.sendall(b"$\x01" + struct.pack(">H", 8) + b"\x81\xcb\x00\x01\x00\x00\x00\x07")  # RTCP BYE

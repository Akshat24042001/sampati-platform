"""RTP packets to whole pictures: H.264 (RFC 6184), H.265 (RFC 7798) and the ONVIF replay time.

ONVIF Streaming Specification 18.06, 6.3: header extension 0xABAC carries the NTP time (UTC) at which the
picture was taken, so the recorder's own play speed does not matter.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

START = b"\x00\x00\x00\x01"
NAL = re.compile(rb"\x00\x00\x01(.)", re.DOTALL)
REPLAY_EXTENSION = 0xABAC
NTP_EPOCH = datetime(1900, 1, 1, tzinfo=UTC)
RTP_HEADER = 12
H264_STAP_A, H264_FU_A = 24, 28
H265_AP, H265_FU = 48, 49


@dataclass(frozen=True, slots=True)
class RtpPacket:
    sequence: int
    timestamp: int
    marker: bool
    payload: bytes
    taken_at: datetime | None


@dataclass(frozen=True, slots=True)
class AccessUnit:
    """One picture as Annex B bytes, with the time it was taken when the recorder says so."""

    data: bytes
    timestamp: int
    taken_at: datetime | None


def is_key(codec: str, data: bytes) -> bool:
    """Can a decoder start at this picture? Read from the first slice of the picture."""
    for found in NAL.finditer(data):
        first = found.group(1)[0]
        kind = first & 0x1F if codec == "h264" else (first >> 1) & 0x3F
        if codec == "h264" and 1 <= kind <= 5:
            return kind == 5
        if codec != "h264" and kind < 32:
            return 16 <= kind <= 21
    return False


def parse_rtp(data: bytes) -> RtpPacket | None:
    """None when it is not a usable RTP version 2 packet."""
    if len(data) < RTP_HEADER or data[0] >> 6 != 2:
        return None
    first, second, sequence, timestamp = struct.unpack(">BBHI", data[:8])
    at = RTP_HEADER + 4 * (first & 0x0F)
    taken: datetime | None = None
    if first & 0x10:
        if len(data) < at + 4:
            return None
        kind, words = struct.unpack(">HH", data[at : at + 4])
        body = data[at + 4 : at + 4 + 4 * words]
        if kind == REPLAY_EXTENSION and len(body) >= 8:
            seconds, fraction = struct.unpack(">II", body[:8])
            taken = NTP_EPOCH + timedelta(seconds=seconds, microseconds=fraction * 1_000_000 // 2**32)
        at += 4 + 4 * words
    end = len(data) - (data[-1] if first & 0x20 else 0)
    if at >= end:
        return None
    return RtpPacket(sequence, timestamp, bool(second & 0x80), data[at:end], taken)


def _aggregated(payload: bytes, at: int) -> list[bytes]:
    units: list[bytes] = []
    while at + 2 <= len(payload):
        size = int.from_bytes(payload[at : at + 2], "big")
        units.append(payload[at + 2 : at + 2 + size])
        at += 2 + size
    return [u for u in units if u]


@dataclass
class Depacketizer:
    """Feed packets in order; `push` returns a picture when one is complete."""

    codec: str  # h264 or hevc
    _units: list[bytes] = field(default_factory=list)
    _part: bytearray | None = None
    _stamp: int | None = None
    _taken: datetime | None = None
    _last: int | None = None
    _broken: bool = False
    lost: int = 0

    def push(self, packet: RtpPacket) -> AccessUnit | None:
        done = None
        if self._stamp is not None and packet.timestamp != self._stamp:
            done = self.flush()
        if self._last is not None and (self._last + 1) & 0xFFFF != packet.sequence:
            self.lost += 1
            self._broken = True
            self._part = None
        self._last = packet.sequence
        self._stamp = packet.timestamp
        self._taken = self._taken or packet.taken_at
        (self._h264 if self.codec == "h264" else self._h265)(packet.payload)
        # The marker ends a picture; a picture ended by a new time stamp was already taken above.
        return done if done is not None or not packet.marker else self.flush()

    def flush(self) -> AccessUnit | None:
        """The picture collected so far. A picture with a lost packet is dropped, not guessed."""
        units, broken = self._units, self._broken
        stamp, taken = self._stamp, self._taken
        self._units, self._part, self._stamp, self._taken, self._broken = [], None, None, None, False
        if not units or broken or stamp is None:
            return None
        return AccessUnit(b"".join(START + u for u in units), stamp, taken)

    def _h264(self, p: bytes) -> None:
        kind = p[0] & 0x1F
        if kind == H264_STAP_A:
            self._units += _aggregated(p, 1)
        elif kind == H264_FU_A and len(p) > 2:
            self._fragment(p[1], bytes([(p[0] & 0xE0) | (p[1] & 0x1F)]), p[2:])
        elif 1 <= kind <= 23:
            self._units.append(p)

    def _h265(self, p: bytes) -> None:
        if len(p) < 3:
            return
        kind = (p[0] >> 1) & 0x3F
        if kind == H265_AP:
            self._units += _aggregated(p, 2)
        elif kind == H265_FU:
            self._fragment(p[2], bytes([(p[0] & 0x81) | ((p[2] & 0x3F) << 1), p[1]]), p[3:])
        elif kind < H265_AP:
            self._units.append(p)

    def _fragment(self, header: int, unit_header: bytes, body: bytes) -> None:
        if header & 0x80:
            self._part = bytearray(unit_header)
        if self._part is None:
            return
        self._part += body
        if header & 0x40:
            self._units.append(bytes(self._part))
            self._part = None

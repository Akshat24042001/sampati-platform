"""Pure helpers for the camera and recorder probe: stream stats, clock parsing, report text."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass(frozen=True, slots=True)
class PacketSample:
    time_s: float
    size: int
    keyframe: bool


@dataclass(frozen=True, slots=True)
class StreamStats:
    codec: str
    width: int
    height: int
    fps: float
    bitrate_kbps: float
    key_spacing_s: float
    seconds: float
    packets: int


def summarize(codec: str, width: int, height: int, samples: list[PacketSample]) -> StreamStats:
    """Measure fps, bitrate and key frame spacing from packet times (seconds) and sizes."""
    if len(samples) < 2:
        return StreamStats(codec, width, height, 0.0, 0.0, 0.0, 0.0, len(samples))
    span = samples[-1].time_s - samples[0].time_s
    if span <= 0:
        return StreamStats(codec, width, height, 0.0, 0.0, 0.0, 0.0, len(samples))
    total = sum(s.size for s in samples)
    keys = [s.time_s for s in samples if s.keyframe]
    gaps = [b - a for a, b in itertools.pairwise(keys)]
    spacing = sum(gaps) / len(gaps) if gaps else 0.0
    return StreamStats(
        codec, width, height, (len(samples) - 1) / span, total * 8 / span / 1000, spacing, span, len(samples)
    )


_TIME = re.compile(r"<localTime>([^<]+)</localTime>")
_ZONE = re.compile(r"<timeZone>([^<]+)</timeZone>")
_POSIX_ZONE = re.compile(r"^[A-Za-z]*([+-]?)(\d{1,2})(?::(\d{2}))?")


def parse_isapi_time(xml: str) -> datetime:
    """Return the device clock as an aware UTC datetime from an ISAPI /System/time reply."""
    found = _TIME.search(xml)
    if found is None:
        raise ValueError("no localTime in reply")
    local = datetime.fromisoformat(found.group(1).strip().replace("Z", "+00:00"))
    if local.tzinfo is not None:
        return local.astimezone(UTC)
    zone = _ZONE.search(xml)
    match = _POSIX_ZONE.match(zone.group(1).strip()) if zone else None
    if match is None:
        raise ValueError("local time without a time zone")
    # Measured on our cameras: wall time 13:58 with "CST+5:30:00" is India time, so "+" means east
    # of UTC here. Other firmware may use the POSIX sign (inverted); verify before trusting.
    hours = int(match.group(2)) + int(match.group(3) or 0) / 60
    ahead = -hours if match.group(1) == "-" else hours
    return (local - timedelta(hours=ahead)).replace(tzinfo=UTC)


def clock_offset_s(device_utc: datetime, sent: datetime, received: datetime) -> float:
    """Device clock minus this PC's clock at the midpoint of the request. Positive: device is ahead."""
    return (device_utc - (sent + (received - sent) / 2)).total_seconds()


def _stat_row(name: str, stream: str, s: StreamStats | None) -> str:
    if s is None or s.packets < 2:
        return f"| {name} | {stream} | failed | | | | | |"
    return (
        f"| {name} | {stream} | {s.codec} | {s.width}x{s.height} | {s.fps:.1f} | "
        f"{s.bitrate_kbps:.0f} | {s.key_spacing_s:.2f} | {s.seconds:.0f} |"
    )


def format_report(
    day: str,
    stream_rows: list[tuple[str, str, StreamStats | None]],
    clock_rows: list[tuple[str, str, float | None]],
    recorder_lines: list[str],
) -> str:
    out = [f"# Camera and recorder measurements, {day}", ""]
    out += ["Read only. Measured from this PC. No passwords are written here.", ""]
    out += ["## Streams", ""]
    out += ["| Camera | Stream | Codec | Size | fps | kbit/s | Key frame every (s) | Seconds measured |"]
    out += ["|---|---|---|---|---|---|---|---|"]
    out += [_stat_row(n, st, s) for n, st, s in stream_rows]
    out += ["", "## Clock offset (device minus this PC, seconds)", "", "| Camera | Host | Offset (s) |"]
    out += ["|---|---|---|"]
    for name, host, off in clock_rows:
        out.append(f"| {name} | {host} | {'unknown' if off is None else f'{off:+.1f}'} |")
    out += ["", "## Recorder", ""]
    out += recorder_lines or ["recorder login not provided, skipped"]
    return "\n".join(out) + "\n"

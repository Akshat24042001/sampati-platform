"""Recorder checks over ISAPI and RTSP playback. Read only, one login per protocol."""

from __future__ import annotations

import logging
import re
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import av
import httpx

from tools.probe_stats import clock_offset_s, parse_isapi_time
from vision.sources.base import redact_url

logger = logging.getLogger("recorder_probe")
TIMEOUT_S = 10.0
PLAYBACK_SECONDS = 30.0

_SEARCH = (
    "<CMSearchDescription><searchID>C1</searchID><trackList><trackID>101</trackID></trackList>"
    "<timeSpanList><timeSpan><startTime>{start}</startTime><endTime>{end}</endTime></timeSpan>"
    "</timeSpanList><maxResults>40</maxResults><searchResultPostion>0</searchResultPostion>"
    "<metadataList><metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor>"
    "</metadataList></CMSearchDescription>"
)
_ITEM = re.compile(r"<startTime>([^<]+)</startTime>\s*<endTime>([^<]+)</endTime>")


def find_ranges(xml: str) -> list[tuple[str, str]]:
    """Recorded (start, end) pairs from a ContentMgmt search reply."""
    return _ITEM.findall(xml)


def playback_url(host: str, user: str, password: str, start: datetime, end: datetime) -> str:
    stamp = "%Y%m%dT%H%M%SZ"
    login = f"{quote(user, safe='')}:{quote(password, safe='')}"
    return (
        f"rtsp://{login}@{host}:554/Streaming/tracks/101"
        f"?starttime={start.strftime(stamp)}&endtime={end.strftime(stamp)}"
    )


def measure_playback_speed(url: str, seconds: float) -> float | None:
    """Video seconds delivered per wall second. About 1.0 means real time only."""
    options = {"rtsp_transport": "tcp", "timeout": str(int(TIMEOUT_S * 1_000_000))}
    try:
        with av.open(url, mode="r", options=options, timeout=TIMEOUT_S) as src:
            stream = src.streams.video[0]
            first: float | None = None
            last = 0.0
            start = time.monotonic()
            for pkt in src.demux(stream):
                if pkt.pts is None or pkt.time_base is None:
                    continue
                last = float(pkt.pts * pkt.time_base)
                first = last if first is None else first
                if time.monotonic() - start >= seconds:
                    break
            wall = time.monotonic() - start
            return None if first is None or wall <= 0 else (last - first) / wall
    except Exception as exc:
        logger.warning("playback from %s failed (%s)", redact_url(url), type(exc).__name__)
        return None


def probe_recorder(host: str, user: str, password: str) -> list[str]:
    lines: list[str] = []
    auth = httpx.DigestAuth(user, password)
    base = f"http://{host}/ISAPI"
    try:
        sent = datetime.now(UTC)
        reply = httpx.get(f"{base}/System/time", auth=auth, timeout=TIMEOUT_S)
        got = datetime.now(UTC)
        if reply.status_code != 200:
            return [f"recorder refused the login (HTTP {reply.status_code}), stopped"]
        off = clock_offset_s(parse_isapi_time(reply.text), sent, got)
        lines.append(f"- Clock offset (recorder minus this PC): {off:+.1f} s")
        end = datetime.now(UTC)
        body = _SEARCH.format(
            start=(end - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            end=end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        found = httpx.post(f"{base}/ContentMgmt/search", content=body, auth=auth, timeout=TIMEOUT_S)
        ranges = find_ranges(found.text) if found.status_code == 200 else []
        lines.append(f"- Search of last 7 days, channel 1: HTTP {found.status_code}, {len(ranges)} segments")
        lines += [f"  - {a} to {b}" for a, b in ranges[:5]]
        if ranges:
            start = datetime.fromisoformat(ranges[0][0].replace("Z", "+00:00"))
            url = playback_url(host, user, password, start, start + timedelta(minutes=5))
            speed = measure_playback_speed(url, PLAYBACK_SECONDS)
            lines.append(f"- Playback speed vs real time: {'unknown' if speed is None else f'{speed:.2f}x'}")
    except (httpx.HTTPError, ValueError) as exc:
        lines.append(f"- Recorder check failed ({type(exc).__name__})")
    return lines

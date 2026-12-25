"""Which stream path a camera uses, when the person does not know it.

First the usual paths of common makes, then the camera's own answer over ONVIF. A refused login stops the
search at once, so the camera account is not locked. Only the Hikvision and Prama path was tried on real
cameras (D54); the others are the makers' usual ones and simply fail and go on when they do not fit.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urlsplit

import httpx

from backend.app.modules.cameras.probe import FailReason, Probe, ProbeError, ProbeResult, ProbeTarget

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Paths:
    sub: str
    main: str


USUAL = (
    Paths("/Streaming/Channels/102", "/Streaming/Channels/101"),  # Hikvision, Prama
    Paths("/cam/realmonitor?channel=1&subtype=1", "/cam/realmonitor?channel=1&subtype=0"),  # Dahua
    Paths("/media/video2", "/media/video1"),  # Uniview
    Paths("/stream2", "/stream1"),  # TP-Link Tapo, VIGI
    Paths("/h264Preview_01_sub", "/h264Preview_01_main"),  # Reolink
)
GO_ON = (FailReason.WRONG_PATH, FailReason.CODEC_UNSUPPORTED)
Ask = Callable[[ProbeTarget, float], list[str]]

ONVIF_URL = "http://{host}/onvif/device_service"
_ENVELOPE = (
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"'
    ' xmlns:t="http://www.onvif.org/ver10/schema" xmlns:m="http://www.onvif.org/ver10/media/wsdl"'
    ' xmlns:d="http://www.onvif.org/ver10/device/wsdl">{head}<s:Body>{body}</s:Body></s:Envelope>'
)
_WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-"
MAX_PROFILES = 4


def _login_head(target: ProbeTarget, now: datetime) -> str:
    nonce, created = secrets.token_bytes(16), now.strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = hashlib.sha1(nonce + created.encode() + target.password.encode(), usedforsecurity=False).digest()
    user = target.username.replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<s:Header><Security xmlns="{_WSSE}wssecurity-secext-1.0.xsd"><UsernameToken><Username>{user}'
        f'</Username><Password Type="{_WSSE}username-token-profile-1.0#PasswordDigest">'
        f"{base64.b64encode(digest).decode()}</Password><Nonce>{base64.b64encode(nonce).decode()}</Nonce>"
        f'<Created xmlns="{_WSSE}wssecurity-utility-1.0.xsd">{created}</Created>'
        "</UsernameToken></Security></s:Header>"
    )


def _tag(name: str, xml: str) -> str | None:
    found = re.search(rf"<(?:\w+:)?{name}\b[^>]*>(.*?)</(?:\w+:)?{name}>", xml, re.DOTALL)
    return found.group(1) if found else None


def _camera_time(xml: str) -> datetime:
    """The camera's own UTC time: it refuses a login stamped with another time, and its clock may be wrong."""
    utc = _tag("UTCDateTime", xml) or ""
    parts = [_tag(n, utc) for n in ("Year", "Month", "Day", "Hour", "Minute", "Second")]
    try:
        year, month, day, hour, minute, second = (int(p or "") for p in parts)
        return datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return datetime.now(UTC)


def onvif_paths(
    target: ProbeTarget, timeout_s: float, transport: httpx.BaseTransport | None = None
) -> list[str]:
    """The camera's own stream paths, or none when it does not speak ONVIF or refuses."""
    url = ONVIF_URL.format(host=target.host)
    with httpx.Client(timeout=timeout_s, transport=transport) as client:

        def call(where: str, body: str, head: str = "") -> str:
            reply = client.post(
                where,
                content=_ENVELOPE.format(head=head, body=body).encode(),
                headers={"Content-Type": "application/soap+xml; charset=utf-8"},
            )
            return reply.text if reply.is_success else ""

        try:
            now = _camera_time(call(url, "<d:GetSystemDateAndTime/>"))
            told = call(url, "<d:GetCapabilities><d:Category>Media</d:Category></d:GetCapabilities>")
            address = urlsplit((_tag("XAddr", _tag("Media", told) or "") or "").strip()).path
            media = f"http://{target.host}{address or '/onvif/Media'}"
            profiles = call(media, "<m:GetProfiles/>", _login_head(target, now))
            out: list[str] = []
            for token in re.findall(r"<(?:\w+:)?Profiles\b[^>]*\btoken=\"([^\"]+)\"", profiles)[
                :MAX_PROFILES
            ]:
                body = (
                    "<m:GetStreamUri><m:StreamSetup><t:Stream>RTP-Unicast</t:Stream><t:Transport>"
                    "<t:Protocol>RTSP</t:Protocol></t:Transport></m:StreamSetup>"
                    f"<m:ProfileToken>{token}</m:ProfileToken></m:GetStreamUri>"
                )
                uri = urlsplit(
                    unescape(_tag("Uri", call(media, body, _login_head(target, now))) or "").strip()
                )
                if uri.scheme == "rtsp" and uri.path:
                    out.append(uri.path + (f"?{uri.query}" if uri.query else ""))
        except (httpx.HTTPError, ValueError) as exc:
            logger.info("no ONVIF answer (%s)", type(exc).__name__)
            return []
    return out


def find_paths(
    target: ProbeTarget, timeout_s: float, probe: Probe, ask: Ask = onvif_paths
) -> tuple[Paths, ProbeResult]:
    """The first path that gives a picture. Raises ProbeError with the plain reason."""

    def attempt(path: str) -> ProbeResult | None:
        try:
            return probe(replace(target, path=path), timeout_s)
        except ProbeError as exc:
            if exc.reason not in GO_ON:
                raise
            return None

    slow = False
    for paths in USUAL:
        try:
            if (result := attempt(paths.sub)) is not None:
                return paths, result
            if (result := attempt(paths.main)) is not None:  # a camera with one stream only
                return Paths(paths.main, paths.main), result
        except ProbeError as exc:
            if exc.reason is not FailReason.TIMED_OUT:
                raise
            slow = True  # some cameras stay silent on a wrong path: ask it instead of waiting each time
            break
    told = list(dict.fromkeys(ask(target, timeout_s)))
    # The makers list the sharp stream first and the light one second.
    for path in [*told[1:2], *told[:1], *told[2:]]:
        if (result := attempt(path)) is not None:
            return Paths(path, told[0]), result
    raise ProbeError(FailReason.TIMED_OUT if slow else FailReason.WRONG_PATH)

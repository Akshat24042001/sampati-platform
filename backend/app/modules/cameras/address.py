"""What people type or paste as a camera address, made into a clean host, port and stream path."""

from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
from urllib.parse import unquote, urlsplit

HOST_MESSAGE = "That address does not look right. Type it like 192.168.1.64"
_NAME = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9_-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9_-]*[A-Za-z0-9])?)*$"
)
_ONLY_NUMBERS = re.compile(r"^[\d.]+$")
LOCAL_PREFIX = 24  # the usual size of an office network


def clean_host(value: str) -> str:
    """Raises ValueError with a plain message when it cannot be an address."""
    host = value.strip()
    if _ONLY_NUMBERS.match(host):
        try:
            return str(ipaddress.IPv4Address(host))
        except ValueError:
            raise ValueError(HOST_MESSAGE) from None
    if not _NAME.match(host):
        raise ValueError(HOST_MESSAGE)
    return host


def clean_path(value: str) -> str:
    """A stream path always starts with a slash. Blank stays blank."""
    path = value.strip()
    return path if not path or path.startswith("/") else f"/{path}"


def unpack(data: Any) -> Any:
    """A whole address pasted in the address box, such as `rtsp://user:pass@192.168.1.5:554/live` or
    `http://192.168.1.5/`, fills the other fields that were left out. Typed fields win."""
    if not isinstance(data, dict) or not isinstance(data.get("host"), str):
        return data
    raw = data["host"].strip()
    if "://" not in raw and "/" not in raw and ":" not in raw:
        return data
    try:
        parts = urlsplit(raw if "://" in raw else f"//{raw}")
        host, port = parts.hostname, parts.port
    except ValueError:
        return data
    if not host:
        return data
    out = {**data, "host": host}
    if parts.scheme in ("rtsp", "rtsps", ""):  # a web page address says nothing about the stream
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        extra = {"port": port, "sub_path": path if path != "/" else ""}
        extra |= {"username": unquote(parts.username or ""), "password": unquote(parts.password or "")}
        for key, found in extra.items():
            if found and out.get(key) in (None, "", 554):
                out[key] = found
    return out


def own_addresses() -> list[str]:
    """This PC's addresses on the networks it is connected to."""
    try:
        found = {str(i[4][0]) for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        return []
    return sorted(a for a in found if not ipaddress.ip_address(a).is_loopback)


def on_other_network(host: str, own: list[str]) -> bool:
    """True when the address is a private one outside every network this PC is on."""
    try:
        camera = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    if not own or not camera.is_private or camera.is_loopback:
        return False
    return not any(camera in ipaddress.ip_network(f"{a}/{LOCAL_PREFIX}", strict=False) for a in own)

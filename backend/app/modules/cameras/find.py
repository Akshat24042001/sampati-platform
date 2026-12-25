"""Find cameras and recorders on this PC's own network, only when a person asks for it.

Two ways together: a WS-Discovery question to all (ONVIF devices answer with their name), and a look at
which devices of the same network answer on the usual video port. No login is sent.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
import time
import uuid
from dataclasses import dataclass
from urllib.parse import unquote

from backend.app.modules.cameras.address import LOCAL_PREFIX, own_addresses

logger = logging.getLogger(__name__)
GROUP = ("239.255.255.250", 3702)
LISTEN_SECONDS = 3.0
RTSP_PORT = 554
CONNECT_SECONDS = 1.0
AT_ONCE = 200
MAX_REPLY = 65535
_SCOPE = re.compile(r"onvif://www\.onvif\.org/(name|hardware)/([^\s<]+)", re.IGNORECASE)
_VIDEO = re.compile(r"NetworkVideoTransmitter|onvif://www\.onvif\.org", re.IGNORECASE)
_PROBE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"'
    ' xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"'
    ' xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"'
    ' xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><e:Header>'
    "<w:MessageID>uuid:{id}</w:MessageID><w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>"
    "<w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>"
    "<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>"
)


@dataclass(frozen=True)
class FoundDevice:
    host: str
    name: str | None


def name_in(reply: str) -> str | None:
    """The model or name a device gives itself."""
    found = {kind.lower(): unquote(text) for kind, text in _SCOPE.findall(reply)}
    return (found.get("name") or found.get("hardware") or "").strip()[:80] or None


def _ask(own: str, seconds: float) -> dict[str, str | None]:
    """One question from one of this PC's networks. Blocking."""
    out: dict[str, str | None] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.bind((own, 0))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(own))
            for _ in range(2):  # UDP may lose one
                sock.sendto(_PROBE.format(id=uuid.uuid4()).encode(), GROUP)
        except OSError:
            return out
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            sock.settimeout(left)
            try:
                data, sender = sock.recvfrom(MAX_REPLY)
            except TimeoutError:
                break
            except OSError:
                continue
            text = data.decode("utf-8", "replace")
            if _VIDEO.search(text):
                out[sender[0]] = name_in(text) or out.get(sender[0])
    return out


async def _answers(host: str, gate: asyncio.Semaphore) -> bool:
    async with gate:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(host, RTSP_PORT), CONNECT_SECONDS)
        except (OSError, TimeoutError):
            return False
        writer.close()
        return True


async def _open_ports(own: list[str]) -> list[str]:
    networks = {ipaddress.ip_network(f"{a}/{LOCAL_PREFIX}", strict=False) for a in own}
    hosts = [str(h) for n in networks if n.is_private and not n.is_link_local for h in n.hosts()]
    gate = asyncio.Semaphore(AT_ONCE)
    wanted = [h for h in hosts if h not in own]
    hits = await asyncio.gather(*(_answers(h, gate) for h in wanted))
    return [h for h, hit in zip(wanted, hits, strict=True) if hit]


async def find_devices(seconds: float = LISTEN_SECONDS) -> list[FoundDevice]:
    own = own_addresses()
    asked = asyncio.gather(*(asyncio.to_thread(_ask, a, seconds) for a in own))
    ports = await _open_ports(own)
    names: dict[str, str | None] = dict.fromkeys(ports)
    for reply in await asked:
        names |= reply
    logger.info("camera search: %d found on %d network(s)", len(names), len(own))
    return [FoundDevice(h, names[h]) for h in sorted(names, key=ipaddress.ip_address)]

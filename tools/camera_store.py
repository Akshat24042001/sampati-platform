"""Read Sampati's own camera list and logins, and build stream URLs. Never logs passwords."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from contracts.secret_store import read_secrets

ROOT = Path(__file__).resolve().parent.parent
CAMERAS_JSON = ROOT / "local" / "cameras.json"
CAMERAS_ENC = ROOT / "secrets" / "cameras.enc"


@dataclass(frozen=True, slots=True)
class CameraInfo:
    id: str
    name: str
    host: str
    port: int
    main_path: str
    sub_path: str


def load_cameras(path: Path = CAMERAS_JSON) -> list[CameraInfo]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [
        CameraInfo(
            id=str(r["id"]),
            name=r["name"],
            host=r["host"],
            port=int(r["port"]),
            main_path=r["main_path"],
            sub_path=r["sub_path"],
        )
        for r in rows
    ]


def load_login(camera_id: str, path: Path = CAMERAS_ENC) -> tuple[str, str]:
    entry = read_secrets(path)[camera_id]
    return str(entry["username"]), str(entry["password"])


def build_rtsp_url(cam: CameraInfo, stream: str, user: str, password: str) -> str:
    path = cam.main_path if stream == "main" else cam.sub_path
    login = f"{quote(user, safe='')}:{quote(password, safe='')}"
    return f"rtsp://{login}@{cam.host}:{cam.port}{path}"


def find_camera(cams: list[CameraInfo], name: str) -> CameraInfo:
    for cam in cams:
        if cam.name.lower() == name.lower():
            return cam
    raise KeyError(f"no camera named {name!r}")

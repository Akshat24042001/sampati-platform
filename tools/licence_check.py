"""Fail when an installed package carries a forbidden licence or name."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger("licence_check")

ALLOWLIST_PATH = Path(__file__).parent / "licence_allowlist.json"
FORBIDDEN_NAMES = frozenset({"ultralytics"})
FORBIDDEN_NAME_PREFIXES = ("rfdetr-plus", "rfdetr_plus")
_LGPL = re.compile(r"\bLGPL|Lesser General Public|Library General Public", re.IGNORECASE)
_GPL_WORDS = re.compile(r"General Public License|Affero", re.IGNORECASE)
OWN_PACKAGES = frozenset({"sampati"})


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _bad_licence(licence: str) -> bool:
    """True for AGPL/GPL/PML. LGPL alone is fine; text is split on ';' and 'and'."""
    for part in re.split(r";|\band\b|\bor\b|,", licence, flags=re.IGNORECASE):
        part = part.strip()
        if not part or _LGPL.search(part):
            continue
        if re.search(r"(?<![A-Za-z])(A?GPL)", part, re.IGNORECASE) or re.search(r"\bPML\b", part):
            return True
        if _GPL_WORDS.search(part):
            return True
    return False


def _bad_name(name: str) -> bool:
    n = _norm(name)
    return n in FORBIDDEN_NAMES or any(n.startswith(_norm(p)) for p in FORBIDDEN_NAME_PREFIXES)


def parse_allowlist(entries: list[dict[str, str]]) -> set[str]:
    """Return allowed normalised names. Each entry needs package and reason."""
    allowed: set[str] = set()
    for entry in entries:
        if not entry.get("package") or not entry.get("reason"):
            raise ValueError(f"allowlist entry needs package and reason: {entry}")
        allowed.add(_norm(entry["package"]))
    return allowed


def find_violations(packages: list[dict[str, Any]], allowed: set[str]) -> list[str]:
    """Pure check over pip-licenses JSON rows. Returns human readable violations."""
    out: list[str] = []
    for pkg in packages:
        name = str(pkg.get("Name", ""))
        licence = str(pkg.get("License", ""))
        if _norm(name) in allowed or _norm(name) in OWN_PACKAGES:
            continue
        if _bad_name(name):
            out.append(f"{name}: forbidden package")
        elif _bad_licence(licence):
            out.append(f"{name}: forbidden licence {licence!r}")
        elif licence.strip().upper() in ("", "UNKNOWN"):
            out.append(f"{name}: licence unknown, check it and add to the allowlist with a reason")
    return out


def _load_allowlist(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return parse_allowlist(data.get("allowed", []))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    cmd = [sys.executable, "-m", "piplicenses", "--format=json", "--with-system"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        logger.error("pip-licenses failed: %s", proc.stderr[-500:])
        return 1
    violations = find_violations(json.loads(proc.stdout), _load_allowlist(ALLOWLIST_PATH))
    for v in violations:
        logger.error("LICENCE: %s", v)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())

"""Run every quality gate. Prints only failures and one summary line."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger("check")

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
TAIL_LINES = 25

CHECKS: list[tuple[str, list[str]]] = [
    ("ruff check", [PY, "-m", "ruff", "check", "."]),
    ("ruff format", [PY, "-m", "ruff", "format", "--check", "."]),
    ("mypy", [PY, "-m", "mypy", "contracts", "vision", "backend", "tools", "tests"]),
    (
        "import-linter",
        [PY, "-c", "import sys; from importlinter.cli import lint_imports_command as m; sys.exit(m())"],
    ),
    ("pytest", [PY, "-m", "pytest", "-q"]),
    ("licences", [PY, str(ROOT / "tools" / "licence_check.py")]),
]


def run_check(cmd: list[str]) -> tuple[bool, str]:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    return proc.returncode == 0, (proc.stdout + proc.stderr)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    failed: list[str] = []
    for name, cmd in CHECKS:
        ok, output = run_check(cmd)
        if not ok:
            failed.append(name)
            tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
            logger.error("FAIL %s\n%s", name, tail)
    if failed:
        logger.error("CHECK FAILED: %s", ", ".join(failed))
        return 1
    logger.info("CHECK OK: %d checks passed", len(CHECKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())

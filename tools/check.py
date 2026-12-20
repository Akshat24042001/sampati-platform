"""Run every quality gate. Prints only failures and one summary line."""

from __future__ import annotations

import logging
import shutil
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
    ("mypy", [PY, "-m", "mypy", "contracts", "buffer", "vision", "backend", "tools", "tests"]),
    (
        "import-linter",
        [PY, "-c", "import sys; from importlinter.cli import lint_imports_command as m; sys.exit(m())"],
    ),
    ("pytest", [PY, "-m", "pytest", "-q"]),
    ("licences", [PY, str(ROOT / "tools" / "licence_check.py")]),
]


FRONTEND = ROOT / "frontend"
FRONTEND_SCRIPTS = ("lint", "typecheck", "test")


def frontend_checks() -> list[tuple[str, list[str]]]:
    """Frontend steps. Build is left out because it is slow."""
    pnpm = shutil.which("pnpm")
    return [(f"frontend {s}", [pnpm or "pnpm", "-C", str(FRONTEND), s]) for s in FRONTEND_SCRIPTS]


def run_check(cmd: list[str]) -> tuple[bool, str]:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    return proc.returncode == 0, (proc.stdout + proc.stderr)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    failed: list[str] = []
    checks = list(CHECKS)
    if not (FRONTEND / "node_modules").is_dir():
        logger.error("FAIL frontend\nfrontend/node_modules is missing. Run: pnpm -C frontend install")
        failed.append("frontend (node_modules missing)")
    elif shutil.which("pnpm") is None:
        logger.error("FAIL frontend\npnpm not found on PATH. Install pnpm 9 or newer.")
        failed.append("frontend (pnpm missing)")
    else:
        checks += frontend_checks()
    for name, cmd in checks:
        ok, output = run_check(cmd)
        if not ok:
            failed.append(name)
            tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
            logger.error("FAIL %s\n%s", name, tail)
    if failed:
        logger.error("CHECK FAILED: %s", ", ".join(failed))
        return 1
    logger.info("CHECK OK: %d checks passed", len(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())

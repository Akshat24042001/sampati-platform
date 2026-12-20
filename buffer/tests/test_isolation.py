"""The buffer must not import vision or backend (also enforced by import-linter in tools/check.py)."""

from __future__ import annotations

import ast
from pathlib import Path


def test_buffer_does_not_import_vision_or_backend() -> None:
    for path in Path(__file__).resolve().parent.parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                assert name.split(".")[0] not in {"vision", "backend"}, path.name

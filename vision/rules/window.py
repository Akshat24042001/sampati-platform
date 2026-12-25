"""Rule time windows (D42). The check lives in contracts so the screens' status uses the same one."""

from __future__ import annotations

from contracts.rules import in_window

__all__ = ["in_window"]

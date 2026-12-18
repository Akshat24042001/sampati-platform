"""Write a blank hand-count CSV with one row per 10-second block per zone (SPEC A3, A9)."""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

HEADER = ["block_start_s", "block_end_s", "zone_id", "hand_count"]
DEFAULT_BLOCK_SECONDS = 10


def make_rows(duration: int, zones: Sequence[str], block: int) -> list[list[str]]:
    """One row per block per zone with hand_count empty. The last block may be shorter."""
    if duration <= 0 or block <= 0:
        raise ValueError("duration and block must be positive")
    rows: list[list[str]] = []
    for start in range(0, duration, block):
        end = min(start + block, duration)
        for zone in zones:
            rows.append([str(start), str(end), zone, ""])
    return rows


def _parse_zones(text: str) -> list[str]:
    return [zone.strip() for zone in text.split(",") if zone.strip()]


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write a blank hand-count CSV.")
    parser.add_argument("--duration-seconds", type=int, required=True)
    parser.add_argument("--zones", required=True, help="Comma separated zone IDs, e.g. z1,z2")
    parser.add_argument("--block-seconds", type=int, default=DEFAULT_BLOCK_SECONDS)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.duration_seconds <= 0 or args.block_seconds <= 0:
        parser.error("--duration-seconds and --block-seconds must be positive")
    if not _parse_zones(args.zones):
        parser.error("--zones needs at least one zone ID")
    return args


def _write_csv(path: Path, rows: Sequence[Sequence[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    args = _parse_args(argv)
    rows = make_rows(args.duration_seconds, _parse_zones(args.zones), args.block_seconds)
    _write_csv(args.out, rows)
    logger.info("Wrote %d rows to %s", len(rows), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

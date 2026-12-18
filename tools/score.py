"""Score predicted block counts against hand counts by rule A3 (SPEC R16).

A block is right when the predicted count equals the hand count. Unknown predicted counts
(blank) are wrong. Hand rows with a blank count are skipped. Hand rows with no predicted row
are wrong ("missing").
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_TARGET = 90.0
Key = tuple[int, int, str]


@dataclass(frozen=True)
class BlockRow:
    """One block in one zone. `count` is None when blank (Unknown for predictions, skipped for hand)."""

    block_start_s: int
    block_end_s: int
    zone_id: str
    count: int | None


@dataclass(frozen=True)
class Score:
    total: int
    right: int
    over: int
    under: int
    unknown: int
    missing: int
    skipped: int
    zone_total: dict[str, int] = field(default_factory=dict)
    zone_right: dict[str, int] = field(default_factory=dict)

    @property
    def percent(self) -> float:
        return _percent(self.right, self.total)

    def zone_percent(self, zone_id: str) -> float:
        return _percent(self.zone_right.get(zone_id, 0), self.zone_total[zone_id])


def _percent(part: int, whole: int) -> float:
    return 0.0 if whole == 0 else part * 100.0 / whole


def _outcome(predicted: int | None, hand: int) -> str:
    if predicted is None:
        return "unknown"
    if predicted == hand:
        return "right"
    return "over" if predicted > hand else "under"


def score(predicted_rows: Sequence[BlockRow], hand_rows: Sequence[BlockRow]) -> Score:
    """Compare every hand-counted block with its predicted count."""
    predicted = {(row.block_start_s, row.block_end_s, row.zone_id): row.count for row in predicted_rows}
    outcomes: Counter[str] = Counter()
    zone_total: Counter[str] = Counter()
    zone_right: Counter[str] = Counter()
    skipped = 0
    for hand in hand_rows:
        if hand.count is None:
            skipped += 1
            continue
        key = (hand.block_start_s, hand.block_end_s, hand.zone_id)
        outcome = _outcome(predicted[key], hand.count) if key in predicted else "missing"
        outcomes[outcome] += 1
        zone_total[hand.zone_id] += 1
        if outcome == "right":
            zone_right[hand.zone_id] += 1
    return Score(
        total=sum(outcomes.values()),
        right=outcomes["right"],
        over=outcomes["over"],
        under=outcomes["under"],
        unknown=outcomes["unknown"],
        missing=outcomes["missing"],
        skipped=skipped,
        zone_total=dict(zone_total),
        zone_right=dict(zone_right),
    )


def _optional_int(text: str | None) -> int | None:
    value = (text or "").strip()
    return int(value) if value else None


def _parse_row(raw: Mapping[str, str | None], count_column: str) -> BlockRow:
    return BlockRow(
        block_start_s=int(raw["block_start_s"] or ""),
        block_end_s=int(raw["block_end_s"] or ""),
        zone_id=(raw["zone_id"] or "").strip(),
        count=_optional_int(raw[count_column]),
    )


def read_rows(path: Path, count_column: str) -> list[BlockRow]:
    """Read a predicted (`count`) or hand (`hand_count`) CSV into block rows."""
    with path.open(newline="", encoding="utf-8") as handle:
        return [_parse_row(raw, count_column) for raw in csv.DictReader(handle)]


def _report(result: Score, target: float) -> None:
    logger.info("Overall: %d of %d blocks right (%.1f%%)", result.right, result.total, result.percent)
    for zone in sorted(result.zone_total):
        logger.info(
            "Zone %s: %d of %d right (%.1f%%)",
            zone,
            result.zone_right.get(zone, 0),
            result.zone_total[zone],
            result.zone_percent(zone),
        )
    logger.info(
        "Over: %d  Under: %d  Unknown: %d  Missing: %d  Skipped: %d",
        result.over,
        result.under,
        result.unknown,
        result.missing,
        result.skipped,
    )
    verdict = "PASS" if result.percent >= target else "FAIL"
    logger.info("Target %.1f%%: %s", target, verdict)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Score predicted block counts against hand counts.")
    parser.add_argument("--predicted", required=True, type=Path)
    parser.add_argument("--hand", required=True, type=Path)
    parser.add_argument("--target", type=float, default=DEFAULT_TARGET)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    args = _parse_args(argv)
    try:
        predicted = read_rows(args.predicted, "count")
        hand = read_rows(args.hand, "hand_count")
    except (OSError, ValueError, KeyError) as exc:
        logger.error("Cannot read input: %s", exc)
        return 2
    result = score(predicted, hand)
    if result.total == 0:
        logger.warning("No hand-counted blocks to score")
    _report(result, args.target)
    return 0 if result.percent >= args.target else 1


if __name__ == "__main__":
    sys.exit(main())

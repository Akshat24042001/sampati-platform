"""How good the safety kit check is on the marked pictures (D48). Pure maths, no model.

Per item, each marked picture gives (best score of that item on its body area, worn or not). At a
level, the item counts as worn when the score reaches the level. "Missed" is worn but said missing
(it raises a wrong alert); "false alarm" is said worn when it was missing (a real alert is lost).
In the usual words these are false negatives and false positives of the kit detector.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from contracts.training import CheckResult, ItemAccuracy, LevelScore

# The same range ppe.min_score allows (docs/SETTINGS.md), in steps of 0.05.
LOWEST_LEVEL = 0.05
HIGHEST_LEVEL = 0.95
LEVEL_STEP = 0.05
LEVEL_DIGITS = 2

Pair = tuple[float, bool]  # (score, worn)


@dataclass(frozen=True)
class ItemPairs:
    item_id: str
    name: str
    pairs: tuple[Pair, ...]


def levels() -> list[float]:
    count = round((HIGHEST_LEVEL - LOWEST_LEVEL) / LEVEL_STEP)
    return [round(LOWEST_LEVEL + n * LEVEL_STEP, LEVEL_DIGITS) for n in range(count + 1)]


def score_at(pairs: Sequence[Pair], level: float) -> LevelScore:
    right = missed = false_alarms = 0
    for score, worn in pairs:
        seen = score >= level
        if seen == worn:
            right += 1
        elif worn:
            missed += 1
        else:
            false_alarms += 1
    return LevelScore(level=level, right=right, missed=missed, false_alarms=false_alarms)


def best_of(scores: Sequence[LevelScore]) -> LevelScore:
    """Most right answers; on a tie the higher level, so fewer missing items pass as worn."""
    return max(scores, key=lambda s: (s.right, s.level))


def summarize(items: Sequence[ItemPairs], current: float, pictures: int) -> CheckResult:
    grid = levels()
    out: list[ItemAccuracy] = []
    for item in items:
        scores = [score_at(item.pairs, level) for level in grid]
        out.append(
            ItemAccuracy(
                item_id=item.item_id,
                name=item.name,
                marked=len(item.pairs),
                now=score_at(item.pairs, current),
                best=best_of(scores),
            )
        )
    every = [p for item in items for p in item.pairs]
    overall = best_of([score_at(every, level) for level in grid])
    return CheckResult(
        current_level=current,
        pictures=pictures,
        items=out,
        best_level=overall.level,
        best_right=overall.right,
        best_marked=len(every),
    )


def right_share(score: LevelScore, marked: int) -> float:
    """Right answers as a share of the marked pictures, 0 when none are marked."""
    return score.right / marked if marked else 0.0

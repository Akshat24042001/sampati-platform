"""Tests for the hand-count template and the A3 scorer (SPEC R16)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.label_template import main as template_main
from tools.label_template import make_rows
from tools.score import BlockRow, read_rows, score
from tools.score import main as score_main

FIXTURES = Path(__file__).parent / "fixtures"
HAND = FIXTURES / "hand_10.csv"


def _row(start: int, end: int, zone: str, count: int | None) -> BlockRow:
    return BlockRow(block_start_s=start, block_end_s=end, zone_id=zone, count=count)


# Template


def test_template_full_blocks_one_row_per_block_per_zone() -> None:
    rows = make_rows(30, ["z1", "z2"], 10)
    assert len(rows) == 6
    assert rows[0] == ["0", "10", "z1", ""]
    assert rows[1] == ["0", "10", "z2", ""]
    assert rows[-1] == ["20", "30", "z2", ""]


def test_template_includes_partial_last_block() -> None:
    rows = make_rows(25, ["z1"], 10)
    assert rows == [["0", "10", "z1", ""], ["10", "20", "z1", ""], ["20", "25", "z1", ""]]


def test_template_cli_writes_header_and_rows(tmp_path: Path) -> None:
    out = tmp_path / "hand.csv"
    code = template_main(["--duration-seconds", "25", "--zones", "z1,z2", "--out", str(out)])
    lines = out.read_text(encoding="utf-8").splitlines()
    assert code == 0
    assert lines[0] == "block_start_s,block_end_s,zone_id,hand_count"
    assert len(lines) == 1 + 6
    assert lines[-1] == "20,25,z2,"


def test_template_cli_rejects_zero_duration(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        template_main(["--duration-seconds", "0", "--zones", "z1", "--out", str(tmp_path / "x.csv")])


# Scorer, fixture CSVs


def test_nine_of_ten_is_90_percent_and_passes_target() -> None:
    predicted = read_rows(FIXTURES / "pred_9of10.csv", "count")
    result = score(predicted, read_rows(HAND, "hand_count"))
    assert (result.right, result.total) == (9, 10)
    assert result.percent == 90.0
    assert score_main(["--predicted", str(FIXTURES / "pred_9of10.csv"), "--hand", str(HAND)]) == 0


def test_eight_of_ten_is_80_percent_and_fails_target() -> None:
    result = score(read_rows(FIXTURES / "pred_8of10.csv", "count"), read_rows(HAND, "hand_count"))
    assert (result.right, result.total) == (8, 10)
    assert result.percent == 80.0
    assert result.over == 1
    assert result.under == 1
    code = score_main(["--predicted", str(FIXTURES / "pred_8of10.csv"), "--hand", str(HAND)])
    assert code == 1


def test_target_flag_changes_the_verdict() -> None:
    args = ["--predicted", str(FIXTURES / "pred_8of10.csv"), "--hand", str(HAND)]
    assert score_main([*args, "--target", "80"]) == 0


def test_per_zone_numbers() -> None:
    result = score(read_rows(FIXTURES / "pred_9of10.csv", "count"), read_rows(HAND, "hand_count"))
    assert result.zone_percent("z1") == 100.0
    assert result.zone_percent("z2") == 80.0
    assert result.over == 1
    assert result.under == 0


# Unknown, missing, skipped


def test_unknown_and_missing_count_as_wrong() -> None:
    result = score(read_rows(FIXTURES / "pred_unknown_missing.csv", "count"), read_rows(HAND, "hand_count"))
    assert result.unknown == 1
    assert result.missing == 1
    assert result.right == 8
    assert result.percent == 80.0
    assert result.zone_percent("z1") == 80.0
    assert result.zone_percent("z2") == 80.0


def test_blank_hand_rows_are_skipped_and_reported() -> None:
    predicted = read_rows(FIXTURES / "pred_9of10.csv", "count")
    result = score(predicted, read_rows(FIXTURES / "hand_blank.csv", "hand_count"))
    assert result.skipped == 2
    assert result.total == 10
    assert result.percent == 90.0


def test_predicted_row_with_no_hand_row_is_ignored() -> None:
    predicted = [_row(0, 10, "z1", 2), _row(50, 60, "z1", 9)]
    result = score(predicted, [_row(0, 10, "z1", 2)])
    assert (result.total, result.right, result.missing) == (1, 1, 0)


def test_empty_input_scores_zero_percent() -> None:
    result = score([], [])
    assert result.total == 0
    assert result.percent == 0.0

from __future__ import annotations

import pytest

from tools.licence_check import find_violations, parse_allowlist


def _pkg(name: str, licence: str) -> list[dict[str, str]]:
    return [{"Name": name, "License": licence}]


def test_gpl_fails() -> None:
    assert find_violations(_pkg("fakepkg", "GNU General Public License v3 (GPLv3)"), set())


def test_agpl_fails() -> None:
    assert find_violations(_pkg("fakepkg", "AGPL-3.0"), set())


def test_lgpl_passes() -> None:
    lic = "GNU Lesser General Public License v3 (LGPLv3)"
    assert not find_violations(_pkg("fakepkg", lic), set())
    assert not find_violations(_pkg("fakepkg", "LGPL-2.1-or-later"), set())


def test_mit_passes() -> None:
    assert not find_violations(_pkg("fakepkg", "MIT License"), set())


def test_ultralytics_fails() -> None:
    assert find_violations(_pkg("ultralytics", "MIT"), set())


def test_rfdetr_plus_fails() -> None:
    assert find_violations(_pkg("rfdetr-plus-extras", "MIT"), set())


def test_pml_fails() -> None:
    assert find_violations(_pkg("fakepkg", "PML"), set())


def test_allowlisted_gpl_passes() -> None:
    allowed = parse_allowlist([{"package": "FakePkg", "reason": "dev tool only"}])
    assert not find_violations(_pkg("fakepkg", "GPL-3.0"), allowed)


def test_allowlist_needs_reason() -> None:
    with pytest.raises(ValueError):
        parse_allowlist([{"package": "x", "reason": ""}])


def test_gpl_written_in_words_fails() -> None:
    rows = [{"Name": "x", "License": "GNU General Public License v3"}]
    assert find_violations(rows, set())


def test_lgpl_written_in_words_passes() -> None:
    rows = [{"Name": "x", "License": "GNU Lesser General Public License v2.1"}]
    assert not find_violations(rows, set())


def test_unknown_licence_fails_unless_allowlisted() -> None:
    rows = [{"Name": "x", "License": "UNKNOWN"}]
    assert find_violations(rows, set())
    assert not find_violations(rows, {"x"})

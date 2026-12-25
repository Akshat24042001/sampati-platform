"""The start menu picks the right web port."""

from __future__ import annotations

import pytest

from tools import panel


def _ports(monkeypatch: pytest.MonkeyPatch, busy: set[int], sampati: set[int]) -> None:
    monkeypatch.setattr(panel, "answers", lambda port: port in busy)
    monkeypatch.setattr(panel, "is_sampati", lambda port: port in sampati)


def test_first_free_port_when_another_app_holds_8000(monkeypatch: pytest.MonkeyPatch) -> None:
    _ports(monkeypatch, busy={8000}, sampati=set())
    assert panel.choose_port() == (8001, False)


def test_running_sampati_is_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    _ports(monkeypatch, busy={8000, 8001}, sampati={8001})
    assert panel.choose_port() == (8001, True)


def test_no_free_port_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    _ports(monkeypatch, busy=set(panel.PORTS), sampati=set())
    with pytest.raises(RuntimeError):
        panel.choose_port()

"""The CLI never takes the password as an argument."""

from __future__ import annotations

import getpass

import pytest

from backend.app.modules.access import cli


def test_password_is_not_an_argument() -> None:
    with pytest.raises(SystemExit):
        cli.main(["create-owner", "--username", "a", "--password", "secret-secret-1"])


def test_mismatched_passwords_stop_before_the_database(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter(["one-long-password-1", "another-long-password"])
    monkeypatch.setattr(getpass, "getpass", lambda _prompt: next(answers))
    assert cli.main(["create-owner", "--username", "a"]) == 1

from pathlib import Path

import pytest

from contracts.secret_store import SecretStoreError, load_key, read_secrets, write_secrets


def test_round_trip_and_key_created(tmp_path: Path) -> None:
    key = tmp_path / "k" / "secret.key"
    out = tmp_path / "s.enc"
    write_secrets(out, {"1": {"username": "admin", "password": "Zx9!unique"}}, key)
    assert len(key.read_bytes()) == 32
    assert read_secrets(out, key)["1"]["password"] == "Zx9!unique"


def test_file_has_no_plaintext(tmp_path: Path) -> None:
    out = tmp_path / "s.enc"
    write_secrets(out, {"1": {"username": "adminuser", "password": "Zx9!unique"}}, tmp_path / "k")
    raw = out.read_bytes()
    assert b"Zx9!unique" not in raw
    assert b"adminuser" not in raw


def test_wrong_key_fails(tmp_path: Path) -> None:
    out = tmp_path / "s.enc"
    write_secrets(out, {"a": "b"}, tmp_path / "k1")
    load_key(tmp_path / "k2")
    with pytest.raises(SecretStoreError):
        read_secrets(out, tmp_path / "k2")


def test_missing_key_not_created_on_read(tmp_path: Path) -> None:
    out = tmp_path / "s.enc"
    write_secrets(out, {"a": "b"}, tmp_path / "k1")
    with pytest.raises(SecretStoreError):
        read_secrets(out, tmp_path / "nokey")
    assert not (tmp_path / "nokey").exists()

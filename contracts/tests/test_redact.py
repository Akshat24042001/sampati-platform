from __future__ import annotations

import logging

from contracts.redact import RedactFilter, install, redact
from contracts.secret_store import decrypt_bytes, encrypt_bytes, load_key

URL = "rtsp://u:secret123@10.0.0.1/x"


def test_redact_masks_credentials_and_keeps_the_rest() -> None:
    assert redact(f"open {URL} now") == "open rtsp://***@10.0.0.1/x now"
    assert redact("rtsp://10.0.0.1:554/x and http://a.b/c") == "rtsp://10.0.0.1:554/x and http://a.b/c"
    assert "secret123" not in redact("a rtsp://u:secret123@h:554/p b rtsp://x:secret123@h2/q")


def test_filter_masks_message_and_arguments() -> None:
    record = logging.LogRecord("t", logging.INFO, "f", 1, "url %s", (URL,), None)
    RedactFilter().filter(record)
    assert "secret123" not in record.getMessage()
    keyed = logging.LogRecord("t", logging.INFO, "f", 1, "k %(u)s", ({"u": URL},), None)
    RedactFilter().filter(keyed)
    assert "secret123" not in keyed.getMessage()


def test_install_adds_the_filter_once_per_handler() -> None:
    logger = logging.getLogger("redact-test")
    logger.handlers = [logging.NullHandler()]
    install(logger)
    install(logger)
    assert sum(isinstance(f, RedactFilter) for f in logger.handlers[0].filters) == 1


def test_encrypt_bytes_round_trip_and_is_not_plain(tmp_path: object) -> None:
    from pathlib import Path

    key_file = Path(str(tmp_path)) / "k.key"
    load_key(key_file)
    blob = encrypt_bytes(b"secret123", key_file)
    assert b"secret123" not in blob
    assert blob != encrypt_bytes(b"secret123", key_file)
    assert decrypt_bytes(blob, key_file) == b"secret123"

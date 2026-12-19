"""Store row builders and settings pick, with no database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from contracts.rules import Compare, Firing, Severity
from contracts.vision import ZoneCount, ZoneState
from vision.config import load_config
from vision.setup_reader import (
    DEFAULT_CHECKS_PER_SECOND,
    KEY_CHECKS,
    KEY_SMOOTHING,
    SettingRow,
    pick_setting,
)
from vision.store import ACTOR, audit_row, explanation_payload, idempotency_key, incident_row

RULE, ZONE, SITE = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
SINCE = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
FIRED = datetime(2026, 1, 1, 10, 0, 30, tzinfo=UTC)


def _firing() -> Firing:
    return Firing(
        rule_id=str(RULE),
        rule_version=3,
        subject_id=str(ZONE),
        measure="people_in_zone",
        value=0,
        compare=Compare.LT,
        threshold=1,
        condition_since=SINCE,
        fired_at=FIRED,
        severity=Severity.HIGH,
    )


def test_idempotency_key_has_rule_version_subject_and_start() -> None:
    assert idempotency_key(_firing()) == f"{RULE}:3:{ZONE}:{SINCE.isoformat()}"


def test_explanation_has_every_firing_field_and_the_extras() -> None:
    zc = ZoneCount(zone_id=str(ZONE), ts=FIRED, count=0, state=ZoneState.EMPTY)
    ex = explanation_payload(
        _firing(),
        model_name="nano",
        smoothing_seconds=3.0,
        checks_per_second=2.0,
        zone_count=zc,
        camera_health={"c": "healthy"},
    )
    for name in Firing.model_fields:
        assert name in ex
    assert ex["model_name"] == "nano" and ex["smoothing_seconds"] == 3.0 and ex["checks_per_second"] == 2.0
    assert ex["zone_count"] == {"count": 0, "state": "empty", "partly_seen": False}
    assert ex["camera_health"] == {"c": "healthy"}


def test_incident_row_matches_the_firing() -> None:
    row = incident_row(_firing(), SITE, "nano", {"x": 1})
    assert row["rule_key"] == RULE and row["subject_id"] == ZONE and row["rule_version"] == 3
    assert row["severity"] == "high" and row["status"] == "open" and row["compare"] == "lt"
    assert row["opened_at"] == FIRED and row["condition_since"] == SINCE
    assert row["idempotency_key"] == idempotency_key(_firing())


def test_audit_row_is_written_by_the_system_label() -> None:
    row = audit_row(SITE, "incident.auto_resolve", RULE, {"status": "resolved"})
    assert row["actor_label"] == ACTOR == "system:vision" and row["entity_id"] == str(RULE)


def test_setting_pick_order_zone_camera_site_default() -> None:
    cam, zone = uuid.uuid4(), uuid.uuid4()
    rows = [
        SettingRow(KEY_SMOOTHING, "site", None, 5.0),
        SettingRow(KEY_SMOOTHING, "camera", cam, 6.0),
        SettingRow(KEY_SMOOTHING, "zone", zone, 7.0),
        SettingRow(KEY_CHECKS, "site", None, 4.0),
    ]
    assert pick_setting(rows, KEY_SMOOTHING, 3.0, cam, zone) == 7.0
    assert pick_setting(rows, KEY_SMOOTHING, 3.0, cam, uuid.uuid4()) == 6.0
    assert pick_setting(rows, KEY_SMOOTHING, 3.0, uuid.uuid4(), None) == 5.0
    assert pick_setting(rows, KEY_CHECKS, 2.0, cam) == 4.0
    assert pick_setting([], KEY_CHECKS, DEFAULT_CHECKS_PER_SECOND) == 2.0


def test_config_env_wins_over_file_and_password_is_not_shown(tmp_path: Path) -> None:
    f = tmp_path / "dev.env"
    f.write_text("SAMPATI_DB_PORT=1111\nSAMPATI_VISION_PASSWORD=secret-x\n", encoding="utf-8")
    cfg = load_config({"SAMPATI_DB_PORT": "2222"}, env_file=f)
    assert cfg.db_port == 2222 and cfg.db_password == "secret-x"
    assert "secret-x" not in repr(cfg)
    assert cfg.media_dir.name == "media"

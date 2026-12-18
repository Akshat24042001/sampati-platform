from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from contracts.vision import (
    Box,
    CameraHealth,
    FrameMeta,
    HealthReason,
    Point,
    ZoneCount,
    ZoneDef,
    ZoneState,
)

NOW = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
SQUARE = [Point(x=0.1, y=0.1), Point(x=0.5, y=0.1), Point(x=0.5, y=0.5), Point(x=0.1, y=0.5)]


def _zone(**kw: object) -> ZoneDef:
    base: dict[str, object] = {
        "zone_id": "z1",
        "name": "Boiler room",
        "polygon": SQUARE,
        "camera_ids": ["c1"],
        "min_people": 1,
    }
    base.update(kw)
    return ZoneDef.model_validate(base)


def test_zone_accepts_valid_square() -> None:
    assert _zone().min_people == 1


def test_zone_rejects_under_three_points() -> None:
    with pytest.raises(ValidationError):
        _zone(polygon=SQUARE[:2])


def test_zone_rejects_flat_shape() -> None:
    line = [Point(x=0.1, y=0.1), Point(x=0.2, y=0.2), Point(x=0.3, y=0.3)]
    with pytest.raises(ValidationError, match="no area"):
        _zone(polygon=line)


def test_zone_rejects_max_below_min() -> None:
    with pytest.raises(ValidationError):
        _zone(min_people=3, max_people=2)


def test_zone_needs_a_camera() -> None:
    with pytest.raises(ValidationError):
        _zone(camera_ids=[])


def test_point_outside_frame_rejected() -> None:
    with pytest.raises(ValidationError):
        Point(x=1.2, y=0.5)


def test_box_foot_is_bottom_centre() -> None:
    foot = Box(x1=0.2, y1=0.1, x2=0.4, y2=0.9).foot
    assert foot.x == pytest.approx(0.3)
    assert foot.y == pytest.approx(0.9)


def test_box_rejects_inverted() -> None:
    with pytest.raises(ValidationError):
        Box(x1=0.4, y1=0.1, x2=0.2, y2=0.9)


def test_naive_time_rejected() -> None:
    with pytest.raises(ValidationError, match="time zone"):
        FrameMeta(camera_id="c1", index=0, ts=datetime(2026, 12, 18), width=640, height=360)


def test_health_reason_means_not_healthy() -> None:
    assert CameraHealth(camera_id="c1", ts=NOW).healthy
    assert not CameraHealth(camera_id="c1", ts=NOW, reason=HealthReason.FROZEN).healthy


def test_count_below_zero_rejected() -> None:
    with pytest.raises(ValidationError):
        ZoneCount(zone_id="z1", ts=NOW, count=-1, state=ZoneState.SHORT)


def test_unknown_cannot_carry_a_number() -> None:
    with pytest.raises(ValidationError):
        ZoneCount(zone_id="z1", ts=NOW, count=0, state=ZoneState.UNKNOWN)


def test_missing_count_must_be_unknown() -> None:
    with pytest.raises(ValidationError):
        ZoneCount(zone_id="z1", ts=NOW, count=None, state=ZoneState.EMPTY)


def test_empty_means_zero() -> None:
    with pytest.raises(ValidationError):
        ZoneCount(zone_id="z1", ts=NOW, count=2, state=ZoneState.EMPTY)
    assert ZoneCount(zone_id="z1", ts=NOW, count=0, state=ZoneState.EMPTY).count == 0


def test_unknown_without_number_accepted() -> None:
    zc = ZoneCount(zone_id="z1", ts=NOW, count=None, state=ZoneState.UNKNOWN)
    assert zc.count is None

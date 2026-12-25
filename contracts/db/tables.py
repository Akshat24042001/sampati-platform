"""Tables that `vision` writes and `backend` reads, defined once as SQLAlchemy Core tables (D26).

Backend ORM models map these same tables with `__table__`. Migration 0006 creates them (and the
foreign keys to `sites`, which are not repeated here), and a backend test compares these
definitions with the migrated database. `audit_log` was made by migration 0002 and is mapped here
so `vision` can insert into it. Nothing here imports `backend` or `vision`.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)

STATUSES = ("open", "acknowledged", "resolved")
MARKS = ("real", "false_alert", "unsure")
RESOLVED_REASONS = ("auto", "user")
END_REASONS = ("cleared", "unknown")  # why the condition of an alert stopped (A-10)
OPEN_INCIDENT_INDEX = "uq_incidents_one_open"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _stamp(name: str, *, nullable: bool = True) -> Column[Any]:
    return Column(name, DateTime(timezone=True), nullable=nullable)


audit_log = Table(
    "audit_log",
    metadata,
    Column("id", Uuid(), primary_key=True, default=uuid.uuid4),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("site_id", Uuid(), nullable=True),
    # No foreign key on the actor: the log must outlive any user row.
    Column("actor_user_id", Uuid(), nullable=True),
    Column("actor_label", String(200), nullable=False),
    Column("action", String(100), nullable=False),
    Column("entity_type", String(100), nullable=False),
    Column("entity_id", String(100), nullable=True),
    Column("old_value", JSONB(), nullable=True),
    Column("new_value", JSONB(), nullable=True),
    Column("source_ip", String(64), nullable=True),
    Column("reason", Text(), nullable=True),
    Index("ix_audit_log_created_at", "created_at"),
    Index("ix_audit_log_entity", "entity_type", "entity_id"),
)

# One row per zone every 10 seconds. The primary key is the (site, zone, time) index.
# Monthly partitions (blueprint 6.1) are not made yet: a plain table is enough until the pilot.
zone_samples = Table(
    "zone_samples",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("zone_key", Uuid(), nullable=False),
    _stamp("ts", nullable=False),
    # Null when the state is Unknown: "can't see" is never stored as a zero (D18).
    Column("count", Integer(), nullable=True),
    Column("state", String(20), nullable=False),
    PrimaryKeyConstraint("site_id", "zone_key", "ts", name="pk_zone_samples"),
)

zone_state_periods = Table(
    "zone_state_periods",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("zone_key", Uuid(), nullable=False),
    Column("state", String(20), nullable=False),
    _stamp("started_at", nullable=False),
    _stamp("ended_at"),
    PrimaryKeyConstraint("site_id", "zone_key", "started_at", name="pk_zone_state_periods"),
)

camera_health_periods = Table(
    "camera_health_periods",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("camera_id", Uuid(), nullable=False),
    Column("healthy", Boolean(), nullable=False),
    Column("reason", String(100), nullable=True),
    _stamp("started_at", nullable=False),
    _stamp("ended_at"),
    PrimaryKeyConstraint("site_id", "camera_id", "started_at", name="pk_camera_health_periods"),
)

incidents = Table(
    "incidents",
    metadata,
    Column("id", Uuid(), primary_key=True, default=uuid.uuid4),
    Column("site_id", Uuid(), nullable=False),
    Column("rule_key", Uuid(), nullable=False),
    Column("rule_version", Integer(), nullable=False),
    # The zone (or camera) the rule watched.
    Column("subject_id", Uuid(), nullable=False),
    Column("severity", String(20), nullable=False),
    Column("status", String(20), nullable=False, server_default="open"),
    _stamp("opened_at", nullable=False),
    _stamp("condition_since", nullable=False),
    Column("measure", String(100), nullable=False),
    Column("compare", String(10), nullable=False),
    Column("threshold", Double(), nullable=False),
    Column("value", Double(), nullable=False),
    Column("model_name", String(100), nullable=False),
    # Counts seen, camera health, who was told (blueprint 1.2 rule 2).
    Column("explanation", JSONB(), nullable=False),
    Column("idempotency_key", String(200), nullable=False),
    # The "by" columns hold the user name or a system label such as system:vision.
    Column("acknowledged_by", String(200), nullable=True),
    _stamp("acknowledged_at"),
    Column("resolved_by", String(200), nullable=True),
    _stamp("resolved_at"),
    Column("resolved_reason", String(10), nullable=True),
    Column("mark", String(20), nullable=True),
    Column("marked_by", String(200), nullable=True),
    _stamp("marked_at"),
    # A repeat inside the rule's quiet time or over its hourly cap adds 1 here, no new incident (D45).
    Column("repeats", Integer(), nullable=False, server_default="0"),
    _stamp("last_repeat_at"),
    # When the condition stopped (A-10): null while it goes on. `unknown` means the camera lost sight.
    _stamp("condition_ended_at"),
    Column("condition_end_reason", String(20), nullable=True),
    # Found later in saved video, after Sampati was off (D53). Times are when it really happened.
    Column("found_late", Boolean(), nullable=False, server_default=text("false")),
    UniqueConstraint("idempotency_key", name="uq_incidents_idempotency_key"),
    CheckConstraint(_in("status", STATUSES), name="status"),
    CheckConstraint(_in("mark", MARKS), name="mark"),
    CheckConstraint(_in("resolved_reason", RESOLVED_REASONS), name="resolved_reason"),
    CheckConstraint(_in("condition_end_reason", END_REASONS), name="condition_end_reason"),
    # One open incident per rule and subject, enforced by the database (R29).
    Index(
        OPEN_INCIDENT_INDEX,
        "site_id",
        "rule_key",
        "subject_id",
        unique=True,
        postgresql_where=text("status <> 'resolved'"),
    ),
    Index("ix_incidents_site_opened", "site_id", "opened_at"),
)

incident_media = Table(
    "incident_media",
    metadata,
    Column("id", Uuid(), primary_key=True, default=uuid.uuid4),
    Column("incident_id", Uuid(), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
    Column("kind", String(30), nullable=False),
    Column("path", Text(), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    # Picture strip (A-11): the order of a `strip` picture and the frame time it shows.
    Column("position", Integer(), nullable=True),
    _stamp("taken_at"),
    Index("ix_incident_media_incident_id", "incident_id"),
)

# Recent foot points (bottom centre of a person box) per camera, as a ring of numbered slots: vision
# overwrites the oldest slot, so the table never grows past the registry value `zone.feet_dots_kept`.
# Positions only. No track id, no person, no image (blueprint 1.3).
foot_points = Table(
    "foot_points",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("camera_id", Uuid(), nullable=False),
    Column("slot", Integer(), nullable=False),
    Column("x", Double(), nullable=False),
    Column("y", Double(), nullable=False),
    _stamp("ts", nullable=False),
    PrimaryKeyConstraint("site_id", "camera_id", "slot", name="pk_foot_points"),
)

# The last frame time vision handled for each camera, so a restart carries on from there.
vision_watermarks = Table(
    "vision_watermarks",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("camera_id", Uuid(), nullable=False),
    _stamp("last_ts", nullable=False),
    PrimaryKeyConstraint("site_id", "camera_id", name="pk_vision_watermarks"),
)

# The published version number vision has loaded, so the screens can say when cameras are updated.
vision_status = Table(
    "vision_status",
    metadata,
    Column("site_id", Uuid(), nullable=False),
    Column("loaded_version", Integer(), nullable=False),
    _stamp("updated_at", nullable=False),
    PrimaryKeyConstraint("site_id", name="pk_vision_status"),
)

# One row per camera and stretch of time Sampati was off (D53). `done_to` moves on as video is checked, so
# a restart carries on from there. `told_at` is set by the backend once the summary went out.
CATCHUP_STATUSES = ("pending", "running", "done", "failed")
catchup_jobs = Table(
    "catchup_jobs",
    metadata,
    Column("id", Uuid(), primary_key=True, default=uuid.uuid4),
    Column("site_id", Uuid(), nullable=False),
    Column("camera_id", Uuid(), nullable=False),
    _stamp("gap_start", nullable=False),
    _stamp("gap_end", nullable=False),
    _stamp("done_to", nullable=False),
    Column("status", String(10), nullable=False, server_default="pending"),
    # Seconds of the gap with no saved video at all, so nobody can know what happened then.
    Column("no_video_seconds", Integer(), nullable=False, server_default="0"),
    Column("found", Integer(), nullable=False, server_default="0"),
    # What was still going on at `done_to` (rule timers, open alerts), so a restart carries on in the middle.
    Column("resume", JSONB(none_as_null=True), nullable=True),
    _stamp("finished_at"),
    _stamp("told_at"),
    UniqueConstraint("camera_id", "gap_start", name="uq_catchup_jobs_camera_id"),
    CheckConstraint(_in("status", CATCHUP_STATUSES), name="status"),
    Index("ix_catchup_jobs_status", "status"),
)

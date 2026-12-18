"""Create the event tables vision writes, the vision role and its rights, and the live notify triggers.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-18

zone_samples is a plain table for now. Monthly partitions (blueprint 6.1) wait until real volume.
"""

from __future__ import annotations

import re

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

CHANNEL = "sampati_live"
NEW_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "incidents.view": ("Owner", "Admin", "Supervisor", "Viewer"),
    "incidents.act": ("Owner", "Admin", "Supervisor"),
}
EVENT_TABLES = (
    "zone_samples",
    "zone_state_periods",
    "camera_health_periods",
    "incidents",
    "incident_media",
    "vision_watermarks",
)
SETUP_TABLES = (
    "sites",
    "cameras",
    "config_versions",
    "zones",
    "zone_cameras",
    "rules",
    "setting_values",
)
APP_UPDATE = ("incidents",)
TRIGGERS = (
    ("incidents", "incident"),
    ("zone_state_periods", "zone_state"),
    ("camera_health_periods", "camera_health"),
)
SAFE_PASSWORD = re.compile(r"^[A-Za-z0-9_\-]+$")

NOTIFY_FUNCTION = f"""
CREATE FUNCTION notify_live() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE entity text;
BEGIN
  IF TG_TABLE_NAME = 'incidents' THEN entity := NEW.id::text;
  ELSIF TG_TABLE_NAME = 'zone_state_periods' THEN entity := NEW.zone_key::text;
  ELSE entity := NEW.camera_id::text; END IF;
  PERFORM pg_notify('{CHANNEL}',
    json_build_object('kind', TG_ARGV[0], 'id', entity, 'site_id', NEW.site_id)::text);
  RETURN NEW;
END $$
"""


def _site() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("site_id", sa.Uuid(), nullable=False)


def _site_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name=f"fk_{table}_site_id_sites")


def _ts(name: str, *, nullable: bool = True) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _create_period_tables() -> None:
    op.create_table(
        "zone_samples",
        _site(),
        sa.Column("zone_key", sa.Uuid(), nullable=False),
        _ts("ts", nullable=False),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(length=20), nullable=False),
        _site_fk("zone_samples"),
        sa.PrimaryKeyConstraint("site_id", "zone_key", "ts", name="pk_zone_samples"),
    )
    op.create_table(
        "zone_state_periods",
        _site(),
        sa.Column("zone_key", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        _ts("started_at", nullable=False),
        _ts("ended_at"),
        _site_fk("zone_state_periods"),
        sa.PrimaryKeyConstraint("site_id", "zone_key", "started_at", name="pk_zone_state_periods"),
    )
    op.create_table(
        "camera_health_periods",
        _site(),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("healthy", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=100), nullable=True),
        _ts("started_at", nullable=False),
        _ts("ended_at"),
        _site_fk("camera_health_periods"),
        sa.PrimaryKeyConstraint("site_id", "camera_id", "started_at", name="pk_camera_health_periods"),
    )
    op.create_table(
        "vision_watermarks",
        _site(),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        _ts("last_ts", nullable=False),
        _site_fk("vision_watermarks"),
        sa.PrimaryKeyConstraint("site_id", "camera_id", name="pk_vision_watermarks"),
    )


def _create_incident_tables() -> None:
    op.create_table(
        "incidents",
        sa.Column("id", sa.Uuid(), nullable=False),
        _site(),
        sa.Column("rule_key", sa.Uuid(), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        _ts("opened_at", nullable=False),
        _ts("condition_since", nullable=False),
        sa.Column("measure", sa.String(length=100), nullable=False),
        sa.Column("compare", sa.String(length=10), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("explanation", postgresql.JSONB(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("acknowledged_by", sa.String(length=200), nullable=True),
        _ts("acknowledged_at"),
        sa.Column("resolved_by", sa.String(length=200), nullable=True),
        _ts("resolved_at"),
        sa.Column("resolved_reason", sa.String(length=10), nullable=True),
        sa.Column("mark", sa.String(length=20), nullable=True),
        sa.Column("marked_by", sa.String(length=200), nullable=True),
        _ts("marked_at"),
        _site_fk("incidents"),
        sa.PrimaryKeyConstraint("id", name="pk_incidents"),
        sa.UniqueConstraint("idempotency_key", name="uq_incidents_idempotency_key"),
        sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_incidents_status"),
        sa.CheckConstraint("mark IN ('real', 'false_alert', 'unsure')", name="ck_incidents_mark"),
        sa.CheckConstraint("resolved_reason IN ('auto', 'user')", name="ck_incidents_resolved_reason"),
    )
    op.create_index(
        "uq_incidents_one_open",
        "incidents",
        ["site_id", "rule_key", "subject_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'resolved'"),
    )
    op.create_index("ix_incidents_site_opened", "incidents", ["site_id", "opened_at"])
    op.create_table(
        "incident_media",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_incident_media_incident_id_incidents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_incident_media"),
    )
    op.create_index("ix_incident_media_incident_id", "incident_media", ["incident_id"])


def _create_triggers() -> None:
    op.execute(NOTIFY_FUNCTION)
    for table, kind in TRIGGERS:
        op.execute(
            f"CREATE TRIGGER trg_{table}_notify AFTER INSERT OR UPDATE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION notify_live('{kind}')"
        )


def _ensure_vision_role(conn: sa.Connection, role: str, password: str) -> None:
    if conn.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": role}).scalar():
        return
    if password and not SAFE_PASSWORD.match(password):
        raise RuntimeError("SAMPATI_VISION_PASSWORD may only contain letters, digits, - and _.")
    login = f"LOGIN PASSWORD '{password}'" if password else "NOLOGIN"
    op.execute(f'CREATE ROLE "{role}" {login} NOSUPERUSER NOCREATEDB NOCREATEROLE')


def _grants() -> None:
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    conn = op.get_bind()
    _ensure_vision_role(conn, vision, settings.vision_password.get_secret_value())
    database = conn.execute(sa.text("SELECT current_database()")).scalar_one()
    op.execute(f'GRANT CONNECT ON DATABASE "{database}" TO "{vision}"')
    op.execute(f'GRANT USAGE ON SCHEMA public TO "{vision}"')
    for table in EVENT_TABLES:
        op.execute(f'REVOKE ALL ON TABLE {table} FROM "{app}", "{vision}"')
        op.execute(f'GRANT SELECT ON TABLE {table} TO "{app}"')
        op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE {table} TO "{vision}"')
    op.execute(f'GRANT UPDATE ON TABLE {", ".join(APP_UPDATE)} TO "{app}"')
    for table in SETUP_TABLES:
        op.execute(f'GRANT SELECT ON TABLE {table} TO "{vision}"')
    op.execute(f'GRANT INSERT ON TABLE audit_log TO "{vision}"')


def _revoke_grants() -> None:
    vision = get_settings().vision_user
    for table in (*SETUP_TABLES, "audit_log"):
        op.execute(f'REVOKE ALL ON TABLE {table} FROM "{vision}"')
    op.execute(f'REVOKE USAGE ON SCHEMA public FROM "{vision}"')
    database = op.get_bind().execute(sa.text("SELECT current_database()")).scalar_one()
    op.execute(f'REVOKE CONNECT ON DATABASE "{database}" FROM "{vision}"')


def _add_permissions() -> None:
    conn = op.get_bind()
    for permission, roles in NEW_PERMISSIONS.items():
        for role in roles:
            role_id = conn.execute(sa.text("SELECT id FROM roles WHERE name = :n"), {"n": role}).scalar_one()
            conn.execute(
                sa.text("INSERT INTO role_permissions (role_id, permission) VALUES (:r, :p)"),
                {"r": role_id, "p": permission},
            )


def upgrade() -> None:
    _create_period_tables()
    _create_incident_tables()
    _create_triggers()
    _grants()
    _add_permissions()


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM role_permissions WHERE permission = ANY(:p)"), {"p": list(NEW_PERMISSIONS)}
    )
    _revoke_grants()
    for table, _ in TRIGGERS:
        op.execute(f"DROP TRIGGER trg_{table}_notify ON {table}")
    op.execute("DROP FUNCTION notify_live()")
    for table in ("incident_media", "incidents", "vision_watermarks", "camera_health_periods",
                  "zone_state_periods", "zone_samples"):  # fmt: skip
        op.drop_table(table)

"""Create cameras, config_versions, zones, zone_cameras, rules. Published versions are read-only.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TABLES = ("cameras", "config_versions", "zones", "zone_cameras", "rules")
LOCKED_MESSAGE = "A published version cannot be changed."

VERSION_FUNCTION = f"""
CREATE FUNCTION forbid_published_version_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status = 'published' THEN RAISE EXCEPTION '{LOCKED_MESSAGE}'; END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$
"""
CHILD_FUNCTION = f"""
CREATE FUNCTION forbid_published_child_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE version_id uuid; current_status text;
BEGIN
  IF TG_OP = 'INSERT' THEN version_id := NEW.config_version_id;
  ELSE version_id := OLD.config_version_id; END IF;
  SELECT status INTO current_status FROM config_versions WHERE id = version_id;
  IF current_status = 'published' THEN RAISE EXCEPTION '{LOCKED_MESSAGE}'; END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$
"""
ZONE_CAMERA_FUNCTION = f"""
CREATE FUNCTION forbid_published_zone_camera_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE target_zone uuid; current_status text;
BEGIN
  IF TG_OP = 'INSERT' THEN target_zone := NEW.zone_id; ELSE target_zone := OLD.zone_id; END IF;
  SELECT v.status INTO current_status FROM zones z JOIN config_versions v ON v.id = z.config_version_id
    WHERE z.id = target_zone;
  IF current_status = 'published' THEN RAISE EXCEPTION '{LOCKED_MESSAGE}'; END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $$
"""


def _id_and_site() -> list[sa.Column]:  # type: ignore[type-arg]
    return [sa.Column("id", sa.Uuid(), nullable=False), sa.Column("site_id", sa.Uuid(), nullable=False)]


def _created() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _create_place_tables() -> None:
    site_fk = sa.ForeignKeyConstraint
    op.create_table(
        "cameras",
        *_id_and_site(),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_kind", sa.String(length=20), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        _created(),
        site_fk(["site_id"], ["sites.id"], name="fk_cameras_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_cameras"),
        sa.UniqueConstraint("site_id", "name", name="uq_cameras_site_id"),
    )
    op.create_table(
        "config_versions",
        *_id_and_site(),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        _created(),
        sa.Column("published_by", sa.String(length=200), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        site_fk(["site_id"], ["sites.id"], name="fk_config_versions_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_config_versions"),
        sa.UniqueConstraint("site_id", "number", name="uq_config_versions_site_id"),
    )
    op.create_index(
        "uq_config_versions_one_draft",
        "config_versions",
        ["site_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )


def _create_setup_tables() -> None:
    site_fk = sa.ForeignKeyConstraint
    op.create_table(
        "zones",
        *_id_and_site(),
        sa.Column("config_version_id", sa.Uuid(), nullable=False),
        sa.Column("zone_key", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("polygon", postgresql.JSONB(), nullable=False),
        sa.Column("min_people", sa.Integer(), nullable=False),
        sa.Column("max_people", sa.Integer(), nullable=True),
        _created(),
        site_fk(["site_id"], ["sites.id"], name="fk_zones_site_id_sites"),
        site_fk(
            ["config_version_id"], ["config_versions.id"], name="fk_zones_config_version_id_config_versions"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_zones"),
        sa.UniqueConstraint("config_version_id", "zone_key", name="uq_zones_config_version_id"),
    )
    op.create_table(
        "zone_cameras",
        sa.Column("zone_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        site_fk(["zone_id"], ["zones.id"], name="fk_zone_cameras_zone_id_zones"),
        site_fk(["camera_id"], ["cameras.id"], name="fk_zone_cameras_camera_id_cameras"),
        sa.PrimaryKeyConstraint("zone_id", "camera_id", name="pk_zone_cameras"),
    )
    op.create_table(
        "rules",
        *_id_and_site(),
        sa.Column("config_version_id", sa.Uuid(), nullable=False),
        sa.Column("rule_key", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("body", postgresql.JSONB(), nullable=False),
        _created(),
        site_fk(["site_id"], ["sites.id"], name="fk_rules_site_id_sites"),
        site_fk(
            ["config_version_id"], ["config_versions.id"], name="fk_rules_config_version_id_config_versions"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rules"),
        sa.UniqueConstraint("config_version_id", "rule_key", name="uq_rules_config_version_id"),
    )


def upgrade() -> None:
    _create_place_tables()
    _create_setup_tables()
    for statement in (VERSION_FUNCTION, CHILD_FUNCTION, ZONE_CAMERA_FUNCTION):
        op.execute(statement)
    op.execute(
        "CREATE TRIGGER config_versions_locked BEFORE UPDATE OR DELETE ON config_versions "
        "FOR EACH ROW EXECUTE FUNCTION forbid_published_version_change()"
    )
    for table in ("zones", "rules"):
        op.execute(
            f"CREATE TRIGGER {table}_locked BEFORE INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION forbid_published_child_change()"
        )
    op.execute(
        "CREATE TRIGGER zone_cameras_locked BEFORE INSERT OR UPDATE OR DELETE ON zone_cameras "
        "FOR EACH ROW EXECUTE FUNCTION forbid_published_zone_camera_change()"
    )
    app_role = get_settings().app_user
    for table in TABLES:
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO "{app_role}"')
    # The seed and later the site wizard create and rename sites as the app role.
    op.execute(f'GRANT INSERT, UPDATE ON TABLE sites TO "{app_role}"')


def downgrade() -> None:
    op.execute(f'REVOKE INSERT, UPDATE ON TABLE sites FROM "{get_settings().app_user}"')
    for table in ("rules", "zone_cameras", "zones"):
        op.drop_table(table)
    op.drop_index("uq_config_versions_one_draft", table_name="config_versions")
    op.drop_table("config_versions")
    op.drop_table("cameras")
    for function in (
        "forbid_published_version_change",
        "forbid_published_child_change",
        "forbid_published_zone_camera_change",
    ):
        op.execute(f"DROP FUNCTION {function}()")

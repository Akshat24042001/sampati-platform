"""zone.type keeps only watch and ignore: a zone is only an area, meaning lives in rules (D51).

Every zone-level `zone.type` value other than `ignore` becomes `watch`. Migrations write no audit
rows in this repo, so the change is recorded in DECISIONS D51 instead. The old purposes cannot be
told apart afterwards, so downgrade leaves the values as they are.

Revision ID: 0020
Revises: 0019
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE setting_values SET value = to_jsonb('watch'::text) "
        "WHERE key = 'zone.type' AND level = 'zone' AND value #>> '{}' IS DISTINCT FROM 'ignore'"
    )


def downgrade() -> None:
    pass

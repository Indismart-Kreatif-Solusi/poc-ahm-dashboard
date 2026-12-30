"""Index violations by time, so finding the latest one never scans all detections."""

import sqlalchemy as sa

from alembic import op

revision = "violidx0001"
down_revision = "live0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_index(
        "ix_detections_violation_time",
        "detections",
        [sa.text("detected_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text("kind = 'safe_zone_violation'"),
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_index("ix_detections_violation_time", table_name="detections")

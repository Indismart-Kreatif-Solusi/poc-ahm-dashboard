"""create cameras and detections

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-25 10:40:00

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    # cameras
    op.add_column("cameras", sa.Column("code", sa.String(length=20), nullable=False))
    op.add_column("cameras", sa.Column("zone_id", sa.Integer(), nullable=False))
    op.add_column(
        "cameras",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "cameras", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("cameras", sa.Column("position_x", sa.Numeric(5, 4), nullable=True))
    op.add_column("cameras", sa.Column("position_y", sa.Numeric(5, 4), nullable=True))
    op.add_column(
        "cameras",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "cameras",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.alter_column(
        "cameras",
        "stream_url",
        existing_type=sa.String(length=500),
        nullable=False,
    )

    op.create_unique_constraint("uq_cameras_code", "cameras", ["code"])
    op.create_foreign_key(
        "fk_cameras_zone",
        "cameras",
        "zones",
        ["zone_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_cameras_stream_url",
        "cameras",
        "stream_url ~ '^(rtsp|https?)://'",
    )
    op.create_check_constraint(
        "ck_cameras_position_x",
        "cameras",
        "position_x IS NULL OR (position_x >= 0 AND position_x <= 1)",
    )
    op.create_check_constraint(
        "ck_cameras_position_y",
        "cameras",
        "position_y IS NULL OR (position_y >= 0 AND position_y <= 1)",
    )
    op.create_check_constraint(
        "ck_cameras_position_pair",
        "cameras",
        "(position_x IS NULL) = (position_y IS NULL)",
    )
    op.execute("CREATE UNIQUE INDEX uq_cameras_name_lower ON cameras (lower(name))")
    op.create_index("ix_cameras_zone", "cameras", ["zone_id"])
    op.create_index("ix_cameras_status", "cameras", ["is_active", "is_online"])

    # detections
    op.create_table(
        "detections",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("camera_id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=True),
        sa.Column("violation_type", sa.String(length=20), nullable=True),
        sa.Column("detail", sa.String(length=200), nullable=True),
        sa.Column("snapshot_key", sa.String(length=300), nullable=True),
        sa.Column("thumbnail_key", sa.String(length=300), nullable=True),
        sa.Column("bounding_boxes", postgresql.JSONB(), nullable=True),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('people_flow', 'safe_zone_violation')",
            name="ck_detections_kind",
        ),
        sa.CheckConstraint(
            "direction IS NULL OR direction IN ('IN', 'OUT')",
            name="ck_detections_direction",
        ),
        sa.CheckConstraint(
            "violation_type IS NULL OR violation_type IN "
            "('restricted_zone', 'safety_line')",
            name="ck_detections_violation_type",
        ),
        sa.CheckConstraint(
            "(kind = 'people_flow' AND direction IN ('IN', 'OUT') "
            "AND violation_type IS NULL AND snapshot_key IS NULL "
            "AND thumbnail_key IS NULL) OR "
            "(kind = 'safe_zone_violation' AND direction IS NULL "
            "AND violation_type IS NOT NULL)",
            name="ck_detections_kind_fields",
        ),
        sa.CheckConstraint(
            "snapshot_key IS NULL OR snapshot_key ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'",
            name="ck_detections_snapshot_key",
        ),
        sa.CheckConstraint(
            "thumbnail_key IS NULL OR thumbnail_key ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'",
            name="ck_detections_thumbnail_key",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_detections_confidence",
        ),
        sa.CheckConstraint(
            "bounding_boxes IS NULL OR jsonb_typeof(bounding_boxes) = 'array'",
            name="ck_detections_bbox",
        ),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_detections_detected_at",
        "detections",
        [sa.text("detected_at DESC"), sa.text("id DESC")],
    )
    op.create_index("ix_detections_zone_time", "detections", ["zone_id", "detected_at"])
    op.create_index(
        "ix_detections_camera_time", "detections", ["camera_id", "detected_at"]
    )
    op.create_index(
        "ix_detections_flow_zone_time",
        "detections",
        ["zone_id", "detected_at"],
        postgresql_where=sa.text("kind = 'people_flow'"),
    )
    op.create_index(
        "ix_detections_violation_time",
        "detections",
        ["detected_at"],
        postgresql_where=sa.text("kind = 'safe_zone_violation'"),
    )
    op.create_index(
        "ix_detections_violation_zone_time",
        "detections",
        ["zone_id", "detected_at"],
        postgresql_where=sa.text("kind = 'safe_zone_violation'"),
    )
    op.create_index(
        "ix_detections_violation_camera_time",
        "detections",
        ["camera_id", "detected_at"],
        postgresql_where=sa.text("kind = 'safe_zone_violation'"),
    )

    # cleanup
    op.drop_table("crowd_events")
    op.drop_table("safe_zone_events")


def downgrade():
    # data detections hilang; kamera kembali ke bentuk 0001.
    op.drop_table("detections")

    op.drop_index("ix_cameras_status", table_name="cameras")
    op.drop_index("ix_cameras_zone", table_name="cameras")
    op.drop_index("uq_cameras_name_lower", table_name="cameras")
    op.drop_constraint("ck_cameras_position_pair", "cameras", type_="check")
    op.drop_constraint("ck_cameras_position_y", "cameras", type_="check")
    op.drop_constraint("ck_cameras_position_x", "cameras", type_="check")
    op.drop_constraint("ck_cameras_stream_url", "cameras", type_="check")
    op.drop_constraint("fk_cameras_zone", "cameras", type_="foreignkey")
    op.drop_constraint("uq_cameras_code", "cameras", type_="unique")
    op.alter_column(
        "cameras",
        "stream_url",
        existing_type=sa.String(length=500),
        nullable=True,
    )
    for column in (
        "updated_at",
        "created_at",
        "position_y",
        "position_x",
        "last_seen_at",
        "is_active",
        "zone_id",
        "code",
    ):
        op.drop_column("cameras", column)

    op.create_table(
        "crowd_events",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("camera_id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"]),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_crowd_events_zone_time", "crowd_events", ["zone_id", "occurred_at"]
    )
    op.create_table(
        "safe_zone_events",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("camera_id", sa.Integer(), nullable=False),
        sa.Column("snapshot_url", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"]),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_safe_zone_events_zone_time", "safe_zone_events", ["zone_id", "occurred_at"]
    )

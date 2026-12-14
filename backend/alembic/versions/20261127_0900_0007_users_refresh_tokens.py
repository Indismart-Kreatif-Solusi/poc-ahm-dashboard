"""Create identity and sessions, and align the monitoring schema.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-27 09:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("role", sa.String(length=20), server_default="viewer", nullable=False),
        sa.Column("position", sa.String(length=80), nullable=False),
        sa.Column("shift", sa.String(length=20), nullable=False),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('admin', 'viewer')", name="ck_users_role"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_users_username_lower",
        "users",
        [sa.text("lower(username)")],
        unique=True,
    )

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("jti", sa.Uuid(), nullable=False),
        sa.Column("replaced_by_jti", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["auth_sessions.id"],
            name="fk_refresh_tokens_session_id_auth_sessions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
    )
    op.create_index(
        "ix_refresh_tokens_user", "refresh_tokens", ["user_id", "expires_at"]
    )

    op.drop_constraint("ck_detections_kind_fields", "detections", type_="check")
    op.create_check_constraint(
        "ck_detections_kind_fields",
        "detections",
        "(kind = 'people_flow' AND direction IS NOT NULL "
        "AND direction IN ('IN', 'OUT') "
        "AND violation_type IS NULL AND snapshot_key IS NULL "
        "AND thumbnail_key IS NULL) OR "
        "(kind = 'safe_zone_violation' AND direction IS NULL "
        "AND violation_type IS NOT NULL)",
    )
    op.drop_constraint("ck_zones_shape", "zones", type_="check")
    op.drop_constraint("ck_detections_bbox", "detections", type_="check")
    op.drop_constraint("uq_cameras_code", "cameras", type_="unique")
    op.drop_constraint("uq_floors_name", "floors", type_="unique")
    op.create_index(
        "uq_floors_name_lower", "floors", [sa.text("lower(name)")], unique=True
    )
    op.create_index(
        "uq_cameras_code_lower", "cameras", [sa.text("lower(code)")], unique=True
    )
    op.drop_column("detections", "detail")
    for index in (
        "ix_detections_flow_zone_time",
        "ix_detections_violation_time",
        "ix_detections_violation_zone_time",
        "ix_detections_violation_camera_time",
    ):
        op.drop_index(index, table_name="detections")


def downgrade():
    raise RuntimeError(
        "Auth session cutover is irreversible: an older backend could accept revoked "
        "tokens. Rollback requires coordinated JWT secret rotation and session invalidation."
    )

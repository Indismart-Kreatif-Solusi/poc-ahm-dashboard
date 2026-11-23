"""create areas master table

Tabel master `areas` untuk data area/okupansi yang ditampilkan dashboard
(mis. Area Tengah, Ramp Masuk, Blok Utara).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-20 15:01:00

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "areas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
        sa.Column("floor", sqlmodel.sql.sqltypes.AutoString(length=60), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("capacity > 0", name="ck_areas_capacity_positive"),
        sa.CheckConstraint("sort_order >= 0", name="ck_areas_sort_order_nonneg"),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="ck_areas_slug_format"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_areas_slug", "areas", ["slug"], unique=True)
    op.create_index(
        "ix_areas_active_order",
        "areas",
        ["sort_order", "id"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )


def downgrade():
    op.drop_index("ix_areas_active_order", table_name="areas")
    op.drop_index("ix_areas_slug", table_name="areas")
    op.drop_table("areas")

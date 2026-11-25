"""create floors, evolve zones, drop areas

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-24 16:19:00

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    # floors
    op.create_table(
        "floors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.CheckConstraint(
            "image_width IS NULL OR image_width > 0",
            name="ck_floors_image_width",
        ),
        sa.CheckConstraint(
            "image_height IS NULL OR image_height > 0",
            name="ck_floors_image_height",
        ),
        sa.CheckConstraint("sort_order >= 0", name="ck_floors_sort_order"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_floors_name"),
    )

    # zones
    op.alter_column("zones", "zone_type", new_column_name="type")
    op.alter_column(
        "zones",
        "type",
        existing_type=sa.String(length=16),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    op.add_column("zones", sa.Column("floor_id", sa.Integer(), nullable=True))
    op.add_column(
        "zones",
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "zones",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("zones", sa.Column("shape", postgresql.JSONB(), nullable=True))
    op.add_column(
        "zones",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "zones",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    op.alter_column("zones", "capacity", existing_type=sa.Integer(), nullable=False)
    op.alter_column("zones", "floor_id", existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key(
        "fk_zones_floor",
        "zones",
        "floors",
        ["floor_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_zones_type",
        "zones",
        "type IN ('parking', 'entry_access', 'exit_access')",
    )
    op.create_check_constraint("ck_zones_capacity", "zones", "capacity > 0")
    op.create_check_constraint("ck_zones_sort_order", "zones", "sort_order >= 0")
    op.create_check_constraint(
        "ck_zones_shape",
        "zones",
        "shape IS NULL OR ("
        "jsonb_typeof(shape) = 'array' AND jsonb_array_length(shape) >= 3"
        ")",
    )
    op.execute("CREATE UNIQUE INDEX uq_zones_name_lower ON zones (lower(name))")
    op.create_index("ix_zones_floor_order", "zones", ["floor_id", "sort_order", "id"])

    # --------------------------------------------------------------- cleanup
    op.drop_table("areas")
    op.execute("DROP TABLE IF EXISTS item")


def downgrade():
    op.drop_index("ix_zones_floor_order", table_name="zones")
    op.drop_index("uq_zones_name_lower", table_name="zones")
    op.drop_constraint("ck_zones_shape", "zones", type_="check")
    op.drop_constraint("ck_zones_sort_order", "zones", type_="check")
    op.drop_constraint("ck_zones_capacity", "zones", type_="check")
    op.drop_constraint("ck_zones_type", "zones", type_="check")
    op.drop_constraint("fk_zones_floor", "zones", type_="foreignkey")

    op.alter_column(
        "zones",
        "type",
        existing_type=sa.String(length=20),
        type_=sa.String(length=16),
        existing_nullable=False,
    )
    op.alter_column("zones", "type", new_column_name="zone_type")
    op.alter_column("zones", "capacity", existing_type=sa.Integer(), nullable=True)
    for column in (
        "updated_at",
        "created_at",
        "shape",
        "is_active",
        "sort_order",
        "floor_id",
    ):
        op.drop_column("zones", column)

    op.drop_table("floors")

    op.create_table(
        "areas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("floor", sa.String(length=60), nullable=False),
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

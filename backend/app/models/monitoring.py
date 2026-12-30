from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Numeric,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlmodel import Field, SQLModel

from app.core.time import now_utc

from .base import created_at_column, updated_at_column


class Floor(SQLModel, table=True):
    __tablename__ = "floors"  # type: ignore

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=60)
    image_url: str | None = Field(default=None, max_length=500)
    image_width: int | None = None
    image_height: int | None = None
    sort_order: int = 0
    is_active: bool = True
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=now_utc, sa_column=updated_at_column())

    __table_args__ = (
        Index("uq_floors_name_lower", text("lower(name)"), unique=True),
        CheckConstraint(
            "image_width IS NULL OR image_width > 0",
            name="ck_floors_image_width",
        ),
        CheckConstraint(
            "image_height IS NULL OR image_height > 0",
            name="ck_floors_image_height",
        ),
        CheckConstraint("sort_order >= 0", name="ck_floors_sort_order"),
    )


class Zone(SQLModel, table=True):
    __tablename__ = "zones"  # type: ignore

    id: int | None = Field(default=None, primary_key=True)
    floor_id: int = Field(foreign_key="floors.id", ondelete="RESTRICT")
    name: str = Field(max_length=100)
    type: str = Field(max_length=20)
    capacity: int
    sort_order: int = 0
    is_active: bool = True
    shape: list | None = Field(
        default=None,
        sa_column=Column(postgresql.JSONB(none_as_null=True), nullable=True),
    )
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=now_utc, sa_column=updated_at_column())

    __table_args__ = (
        CheckConstraint(
            "type IN ('parking', 'entry_access', 'exit_access')",
            name="ck_zones_type",
        ),
        CheckConstraint("capacity > 0", name="ck_zones_capacity"),
        CheckConstraint("sort_order >= 0", name="ck_zones_sort_order"),
        Index("ix_zones_floor_order", "floor_id", "sort_order", "id"),
        Index("uq_zones_name_lower", text("lower(name)"), unique=True),
    )


CAMERA_CODE_MAX_LENGTH = 20


class Camera(SQLModel, table=True):
    __tablename__ = "cameras"  # type: ignore

    id: int | None = Field(default=None, primary_key=True)
    zone_id: int = Field(foreign_key="zones.id", ondelete="RESTRICT")
    code: str = Field(max_length=CAMERA_CODE_MAX_LENGTH)
    name: str = Field(max_length=100)
    stream_url: str = Field(max_length=500)
    is_active: bool = True
    is_online: bool = False
    last_seen_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    position_x: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(5, 4), nullable=True)
    )
    position_y: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(5, 4), nullable=True)
    )
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=now_utc, sa_column=updated_at_column())

    __table_args__ = (
        Index("uq_cameras_code_lower", text("lower(code)"), unique=True),
        CheckConstraint(
            "stream_url ~ '^(rtsp|https?)://'", name="ck_cameras_stream_url"
        ),
        CheckConstraint(
            "position_x IS NULL OR (position_x >= 0 AND position_x <= 1)",
            name="ck_cameras_position_x",
        ),
        CheckConstraint(
            "position_y IS NULL OR (position_y >= 0 AND position_y <= 1)",
            name="ck_cameras_position_y",
        ),
        CheckConstraint(
            "(position_x IS NULL) = (position_y IS NULL)",
            name="ck_cameras_position_pair",
        ),
        Index("ix_cameras_zone", "zone_id"),
        Index("ix_cameras_status", "is_active", "is_online"),
        Index("uq_cameras_name_lower", text("lower(name)"), unique=True),
    )


class Detection(SQLModel, table=True):
    __tablename__ = "detections"  # type: ignore

    id: int | None = Field(default=None, sa_column=Column(BigInteger, primary_key=True))
    kind: str = Field(max_length=20)
    detected_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    zone_id: int = Field(foreign_key="zones.id", ondelete="RESTRICT")
    camera_id: int = Field(foreign_key="cameras.id", ondelete="RESTRICT")
    direction: str | None = Field(default=None, max_length=3)
    violation_type: str | None = Field(default=None, max_length=20)
    snapshot_key: str | None = Field(default=None, max_length=300)
    thumbnail_key: str | None = Field(default=None, max_length=300)
    bounding_boxes: list | None = Field(
        default=None,
        sa_column=Column(postgresql.JSONB(none_as_null=True), nullable=True),
    )
    confidence: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(4, 3), nullable=True)
    )
    description: str | None = Field(default=None, max_length=300)
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())

    __table_args__ = (
        CheckConstraint(
            "kind IN ('people_flow', 'safe_zone_violation')",
            name="ck_detections_kind",
        ),
        CheckConstraint(
            "direction IS NULL OR direction IN ('IN', 'OUT')",
            name="ck_detections_direction",
        ),
        CheckConstraint(
            "violation_type IS NULL OR violation_type IN "
            "('restricted_zone', 'safety_line')",
            name="ck_detections_violation_type",
        ),
        CheckConstraint(
            "(kind = 'people_flow' AND direction IS NOT NULL "
            "AND direction IN ('IN', 'OUT') "
            "AND violation_type IS NULL AND snapshot_key IS NULL "
            "AND thumbnail_key IS NULL) OR "
            "(kind = 'safe_zone_violation' AND direction IS NULL "
            "AND violation_type IS NOT NULL)",
            name="ck_detections_kind_fields",
        ),
        CheckConstraint(
            "snapshot_key IS NULL OR snapshot_key ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'",
            name="ck_detections_snapshot_key",
        ),
        CheckConstraint(
            "thumbnail_key IS NULL OR thumbnail_key ~ '^[A-Za-z0-9][A-Za-z0-9._-]*$'",
            name="ck_detections_thumbnail_key",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_detections_confidence",
        ),
        
        Index(
            "ix_detections_detected_at",
            text("detected_at DESC"),
            text("id DESC"),
        ),
        Index("ix_detections_zone_time", "zone_id", "detected_at"),
        Index("ix_detections_camera_time", "camera_id", "detected_at"),
        Index(
            "ix_detections_violation_time",
            text("detected_at DESC"),
            text("id DESC"),
            postgresql_where=text("kind = 'safe_zone_violation'"),
        ),
    )

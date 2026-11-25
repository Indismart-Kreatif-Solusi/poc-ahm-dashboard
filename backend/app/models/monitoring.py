from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


def created_at_column():
    return Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def updated_at_column():
    return Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Floor(SQLModel, table=True):
    __tablename__ = "floors"  # type: ignore

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=60)
    image_url: str | None = Field(default=None, max_length=500)
    image_width: int | None = None
    image_height: int | None = None
    sort_order: int = 0
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=utcnow, sa_column=updated_at_column())

    __table_args__ = (
        UniqueConstraint("name", name="uq_floors_name"),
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
    created_at: datetime = Field(default_factory=utcnow, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=utcnow, sa_column=updated_at_column())

    __table_args__ = (
        CheckConstraint(
            "type IN ('parking', 'entry_access', 'exit_access')",
            name="ck_zones_type",
        ),
        CheckConstraint("capacity > 0", name="ck_zones_capacity"),
        CheckConstraint("sort_order >= 0", name="ck_zones_sort_order"),
        CheckConstraint(
            "shape IS NULL OR ("
            "jsonb_typeof(shape) = 'array' AND jsonb_array_length(shape) >= 3"
            ")",
            name="ck_zones_shape",
        ),
        Index("ix_zones_floor_order", "floor_id", "sort_order", "id"),
        Index("uq_zones_name_lower", text("lower(name)"), unique=True),
    )

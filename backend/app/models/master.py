from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import Field as PydField
from sqlalchemy import CheckConstraint, Column, DateTime, Index, func, text
from sqlmodel import Field, SQLModel

SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class AreaBase(SQLModel):
    slug: Annotated[str, PydField(max_length=64, pattern=SLUG)] = Field(
        index=True, unique=True
    )
    name: str = Field(min_length=1, max_length=120)
    floor: str = Field(max_length=60)
    capacity: int = Field(gt=0)
    sort_order: int = Field(default=0, ge=0)


class Area(AreaBase, table=True):
    __tablename__: Any = "areas"

    id: int | None = Field(default=None, primary_key=True)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), server_default=func.now(), nullable=False
        )
    )
    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            server_default=func.now(),
            onupdate=func.now(),
            nullable=False,
        )
    )

    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_areas_capacity_positive"),
        CheckConstraint("sort_order >= 0", name="ck_areas_sort_order_nonneg"),
        CheckConstraint(f"slug ~ '{SLUG}'", name="ck_areas_slug_format"),
        Index(
            "ix_areas_active_order",
            "sort_order",
            "id",
            postgresql_where=text("is_active"),
        ),
    )


class AreaRead(SQLModel):
    id: str  # Area.slug
    name: str
    floor: str
    capacity: int
    order: int

    @classmethod
    def from_row(cls, a: Area) -> AreaRead:
        return cls(
            id=a.slug,
            name=a.name,
            floor=a.floor,
            capacity=a.capacity,
            order=a.sort_order,
        )


class AreaListResponse(SQLModel):
    data: list[AreaRead]

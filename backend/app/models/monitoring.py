"""Skema MVP minimal: 2 master (zones, cameras) + 2 tabel event dari engine AI.

1. crowd_events     : orang masuk/keluar ruangan  -> okupansi / crowd
                      jumlah orang di ruangan = jumlah 'in' - jumlah 'out'
2. safe_zone_events : orang terdeteksi masuk area terlarang -> pelanggaran
                      (tanpa in/out, satu baris = satu deteksi)
"""
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import BigInteger, Column, DateTime, Index, Integer
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# BIGSERIAL di PostgreSQL; INTEGER di SQLite supaya auto-increment tetap jalan.
def big_pk() -> Column:
    return Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)


class ZoneType(str, Enum):
    ROOM = "room"            # ruangan yang dihitung okupansinya
    SAFE_ZONE = "safe_zone"  # area terlarang


class Direction(str, Enum):
    IN = "in"
    OUT = "out"


# ---------- master ----------

class Zone(SQLModel, table=True):
    __tablename__ = "zones"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    zone_type: str = Field(max_length=16)  # nilai dari ZoneType
    capacity: int | None = None            # hanya untuk room


class Camera(SQLModel, table=True):
    __tablename__ = "cameras"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    stream_url: str | None = Field(default=None, max_length=500)
    is_online: bool = False


# ---------- event dari engine AI ----------

class CrowdEvent(SQLModel, table=True):
    """Satu baris = satu orang masuk atau keluar ruangan."""
    __tablename__ = "crowd_events"
    __table_args__ = (Index("ix_crowd_events_zone_time", "zone_id", "occurred_at"),)

    id: int | None = Field(default=None, sa_column=big_pk())
    occurred_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    zone_id: int = Field(foreign_key="zones.id")
    camera_id: int = Field(foreign_key="cameras.id")
    direction: str = Field(max_length=3)   # "in" / "out"


class SafeZoneEvent(SQLModel, table=True):
    """Satu baris = satu deteksi orang di area terlarang (pelanggaran)."""
    __tablename__ = "safe_zone_events"
    __table_args__ = (Index("ix_safe_zone_events_zone_time", "zone_id", "occurred_at"),)

    id: int | None = Field(default=None, sa_column=big_pk())
    occurred_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    zone_id: int = Field(foreign_key="zones.id")
    camera_id: int = Field(foreign_key="cameras.id")
    snapshot_url: str | None = Field(default=None, max_length=500)  # bukti foto


# ---------- schema request dari engine AI ----------

class CrowdEventCreate(SQLModel):
    zone_id: int
    camera_id: int
    direction: Direction
    occurred_at: datetime | None = None


class SafeZoneEventCreate(SQLModel):
    zone_id: int
    camera_id: int
    snapshot_url: str | None = None
    occurred_at: datetime | None = None

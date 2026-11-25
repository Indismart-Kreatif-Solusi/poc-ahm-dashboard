from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.models import Floor, Zone

ZONE_TYPE_LABELS = {
    "parking": "Parkir",
    "entry_access": "Akses masuk",
    "exit_access": "Akses keluar",
}


def zone_type_label(zone_type: str) -> str:
    return ZONE_TYPE_LABELS.get(zone_type, zone_type)


def zone_ref(zone: Zone) -> dict:
    return {
        "id": zone.id,
        "name": zone.name,
        "type": zone.type,
        "type_label": zone_type_label(zone.type),
    }


def list_zones(session: Session, zone_type: str | None = None) -> list[Zone]:
    stmt = (
        select(Zone)
        .where(col(Zone.is_active).is_(True))
        .order_by(col(Zone.sort_order), col(Zone.id))
    )
    if zone_type:
        stmt = stmt.where(col(Zone.type) == zone_type)
    return list(session.execute(stmt).scalars().all())


def zone_name_taken(session: Session, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(col(Zone.id)).where(func.lower(Zone.name) == name.strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(col(Zone.id) != exclude_id)
    return session.execute(stmt).first() is not None


def first_floor(session: Session) -> Floor:
    floor = (
        session.execute(
            select(Floor).where(col(Floor.is_active).is_(True)).order_by(col(Floor.id))
        )
        .scalars()
        .first()
    )
    if floor is None:
        raise AppError(500, "INTERNAL_ERROR", "Floor belum dikonfigurasi")
    return floor


def create_zone(session: Session, *, name: str, type_: str, capacity: int) -> Zone:
    if zone_name_taken(session, name):
        raise AppError(409, "CONFLICT", "Nama zona sudah dipakai")
    floor = first_floor(session)
    if floor.id is None:
        raise AppError(500, "INTERNAL_ERROR", "Floor belum dikonfigurasi")
    max_order = session.execute(
        select(func.coalesce(func.max(Zone.sort_order), 0))
    ).scalar_one()
    zone = Zone(
        floor_id=floor.id,
        name=name.strip(),
        type=type_,
        capacity=capacity,
        sort_order=int(max_order) + 1,
        is_active=True,
    )
    session.add(zone)
    session.commit()
    session.refresh(zone)
    return zone


def update_zone(
    session: Session,
    zone: Zone,
    *,
    name: str,
    type_: str,
    capacity: int,
) -> Zone:
    if zone_name_taken(session, name, exclude_id=zone.id):
        raise AppError(409, "CONFLICT", "Nama zona sudah dipakai")
    zone.name = name.strip()
    zone.type = type_
    zone.capacity = capacity
    zone.updated_at = datetime.now(UTC)
    session.add(zone)
    session.commit()
    session.refresh(zone)
    return zone

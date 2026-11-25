import re
from datetime import UTC, datetime

from sqlalchemy import and_, func, not_, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.time import iso_wib
from app.models import Camera, Detection, Floor, Zone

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


def delete_zone(session: Session, zone: Zone) -> None:
    cameras = session.execute(
        select(func.count()).select_from(Camera).where(col(Camera.zone_id) == zone.id)
    ).scalar_one()
    detections = session.execute(
        select(func.count())
        .select_from(Detection)
        .where(col(Detection.zone_id) == zone.id)
    ).scalar_one()
    if cameras or detections:
        raise AppError(409, "CONFLICT", "Zona masih dipakai kamera atau deteksi")
    session.delete(zone)
    session.commit()


def _online_filter():
    return and_(col(Camera.is_active).is_(True), col(Camera.is_online).is_(True))


def list_cameras(
    session: Session,
    *,
    status: str | None = None,
    zone_id: int | None = None,
) -> list[tuple[Camera, Zone]]:
    stmt = select(Camera, Zone).join(Zone)
    if zone_id is not None:
        stmt = stmt.where(col(Camera.zone_id) == zone_id)
    if status == "online":
        stmt = stmt.where(_online_filter())
    elif status == "offline":
        stmt = stmt.where(not_(_online_filter()))
    stmt = stmt.order_by(func.length(col(Camera.code)), col(Camera.code))
    return [(camera, zone) for camera, zone in session.execute(stmt).all()]


def camera_counts(session: Session) -> dict:
    """Fleet-wide counts for the C1 header ("6 kamera · 5 online"), ignoring filters."""
    total, online = session.execute(
        select(func.count(), func.count().filter(_online_filter())).select_from(Camera)
    ).one()
    return {"total": total, "online": online, "offline": total - online}


def camera_status(camera: Camera) -> str:
    return "online" if camera.is_active and camera.is_online else "offline"


def camera_detail(camera: Camera, zone: Zone) -> dict:
    return {
        "id": camera.id,
        "code": camera.code,
        "name": camera.name,
        "stream_url": camera.stream_url,
        "is_active": camera.is_active,
        "status": camera_status(camera),
        "last_seen_at": iso_wib(camera.last_seen_at),
        "zone": {"id": zone.id, "name": zone.name, "type": zone.type},
    }


def camera_name_taken(
    session: Session, name: str, exclude_id: int | None = None
) -> bool:
    stmt = select(col(Camera.id)).where(func.lower(Camera.name) == name.strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(col(Camera.id) != exclude_id)
    return session.execute(stmt).first() is not None


def _next_camera_code(session: Session) -> str:
    codes = session.execute(select(col(Camera.code))).scalars().all()
    numbers = [
        int(match.group(1))
        for code in codes
        if (match := re.match(r"^CAM-(\d+)$", code))
    ]
    return f"CAM-{max(numbers, default=0) + 1:02d}"


def _camera_code_from_name(session: Session, name: str) -> str:
    match = re.match(r"^(CAM-\d+)", name.strip(), re.IGNORECASE)
    if match:
        code = match.group(1).upper()
        exists = session.execute(
            select(col(Camera.id)).where(col(Camera.code) == code)
        ).first()
        if exists is None:
            return code
    return _next_camera_code(session)


def create_camera(
    session: Session,
    *,
    name: str,
    stream_url: str,
    zone_id: int,
    is_active: bool,
) -> Camera:
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise AppError(
            400,
            "VALIDATION_ERROR",
            "Zona tidak ditemukan",
            [{"field": "zone_id", "message": "Zona tidak ditemukan"}],
        )
    if camera_name_taken(session, name):
        raise AppError(409, "CONFLICT", "Nama kamera sudah dipakai")
    camera = Camera(
        zone_id=zone_id,
        code=_camera_code_from_name(session, name),
        name=name.strip(),
        stream_url=stream_url,
        is_active=is_active,
        is_online=False,
    )
    session.add(camera)
    session.commit()
    session.refresh(camera)
    return camera


def update_camera(
    session: Session,
    camera: Camera,
    *,
    name: str,
    stream_url: str,
    zone_id: int,
    is_active: bool,
) -> Camera:
    if session.get(Zone, zone_id) is None:
        raise AppError(
            400,
            "VALIDATION_ERROR",
            "Zona tidak ditemukan",
            [{"field": "zone_id", "message": "Zona tidak ditemukan"}],
        )
    if camera_name_taken(session, name, exclude_id=camera.id):
        raise AppError(409, "CONFLICT", "Nama kamera sudah dipakai")
    camera.name = name.strip()
    camera.stream_url = stream_url
    camera.zone_id = zone_id
    camera.is_active = is_active
    camera.updated_at = datetime.now(UTC)
    session.add(camera)
    session.commit()
    session.refresh(camera)
    return camera


def delete_camera(session: Session, camera: Camera) -> None:
    detections = session.execute(
        select(func.count())
        .select_from(Detection)
        .where(col(Detection.camera_id) == camera.id)
    ).scalar_one()
    if detections:
        raise AppError(409, "CONFLICT", "Kamera masih punya riwayat deteksi")
    session.delete(camera)
    session.commit()

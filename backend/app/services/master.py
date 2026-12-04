import re

from sqlalchemy import and_, func, not_, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError, register_constraint_messages
from app.core.time import iso_wib
from app.models import Camera, Floor, Zone
from app.models.monitoring import CAMERA_CODE_MAX_LENGTH

register_constraint_messages(
    {
        "uq_zones_name_lower": "Nama zona sudah dipakai",
        "uq_cameras_name_lower": "Nama kamera sudah dipakai",
        "uq_cameras_code_lower": "Kode kamera sudah dipakai",
        "uq_floors_name_lower": "Nama lantai sudah dipakai",
    }
)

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


def zone_item(zone: Zone) -> dict:
    return {**zone_ref(zone), "capacity": zone.capacity}


def ensure_zone(session: Session, zone_id: int) -> Zone:
    zone = session.get(Zone, zone_id)
    if zone is None or not zone.is_active:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    return zone


def list_zones(session: Session, zone_type: str | None = None) -> list[Zone]:
    stmt = (
        select(Zone)
        .where(col(Zone.is_active).is_(True))
        .order_by(col(Zone.sort_order), col(Zone.id))
    )
    if zone_type:
        stmt = stmt.where(col(Zone.type) == zone_type)
    return list(session.execute(stmt).scalars().all())


def name_taken(
    session: Session, model, name: str, exclude_id: int | None = None
) -> bool:
    stmt = select(model.id).where(func.lower(model.name) == name.strip().lower())
    if exclude_id is not None:
        stmt = stmt.where(model.id != exclude_id)
    return session.execute(stmt).first() is not None


def first_floor(session: Session) -> Floor:
    floor = (
        session.execute(
            select(Floor)
            .where(col(Floor.is_active).is_(True))
            .order_by(col(Floor.id))
            .limit(1)
        )
        .scalars()
        .first()
    )
    if floor is None:
        raise AppError(500, "INTERNAL_ERROR", "Floor belum dikonfigurasi")
    return floor


def create_zone(session: Session, *, name: str, type_: str, capacity: int) -> dict:
    if name_taken(session, Zone, name):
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
    session.flush()
    result = zone_item(zone)
    session.commit()
    return result


def update_zone(
    session: Session,
    zone_id: int,
    *,
    name: str,
    type_: str,
    capacity: int,
) -> dict:
    zone = session.execute(
        select(Zone)
        .where(col(Zone.id) == zone_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if zone is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    if name_taken(session, Zone, name, exclude_id=zone.id):
        raise AppError(409, "CONFLICT", "Nama zona sudah dipakai")
    zone.name = name.strip()
    zone.type = type_
    zone.capacity = capacity
    session.flush()
    result = zone_item(zone)
    session.commit()
    return result


def delete_zone(session: Session, zone_id: int) -> None:
    zone = session.execute(
        select(Zone)
        .where(col(Zone.id) == zone_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if zone is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    has_cameras = session.execute(
        select(select(Camera).where(col(Camera.zone_id) == zone.id).exists())
    ).scalar_one()
    if has_cameras:
        raise AppError(409, "CONFLICT", "Zona masih dipakai kamera")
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


def camera_counts(session: Session, *, zone_id: int | None = None) -> dict:
    """Counts for the C1 header, optionally zone-scoped."""
    stmt = select(func.count(), func.count().filter(_online_filter())).select_from(
        Camera
    )
    if zone_id is not None:
        stmt = stmt.where(col(Camera.zone_id) == zone_id)
    total, online = session.execute(stmt).one()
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
        "zone": zone_ref(zone),
    }


CAMERA_CODE_LOCK = 0x43414D  # "CAM"; transaction-scoped advisory lock


def lock_camera_codes(session: Session) -> None:
    """Serialkan pembuatan kamera agar max+1 tidak balapan."""
    session.execute(select(func.pg_advisory_xact_lock(CAMERA_CODE_LOCK)))


def _next_camera_code(session: Session) -> str:
    codes = session.execute(select(col(Camera.code))).scalars().all()
    numbers = [
        int(match.group(1))
        for code in codes
        if (match := re.match(r"^CAM-(\d+)$", code, re.IGNORECASE))
    ]
    next_code = f"CAM-{max(numbers, default=0) + 1:02d}"
    if len(next_code) > CAMERA_CODE_MAX_LENGTH:
        raise AppError(409, "CONFLICT", "Kode kamera sudah habis")
    return next_code


def _camera_code_from_name(session: Session, name: str) -> str:
    match = re.match(r"^(CAM-\d+)", name.strip(), re.IGNORECASE)
    if match:
        code = match.group(1).upper()
        if len(code) > CAMERA_CODE_MAX_LENGTH:
            raise AppError(400, "VALIDATION_ERROR", "Kode kamera terlalu panjang")
        exists = session.execute(
            select(col(Camera.id)).where(func.lower(col(Camera.code)) == code.lower())
        ).first()
        if exists is not None:
            raise AppError(409, "CONFLICT", "Kode kamera sudah dipakai")
        return code
    return _next_camera_code(session)


def create_camera(
    session: Session,
    *,
    name: str,
    stream_url: str,
    zone_id: int,
    is_active: bool,
) -> dict:
    lock_camera_codes(session)
    zone = session.execute(
        select(Zone)
        .where(col(Zone.id) == zone_id)
        .with_for_update(read=True, key_share=True)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if zone is None or not zone.is_active:
        raise AppError(
            400,
            "VALIDATION_ERROR",
            "Zona tidak ditemukan",
            [{"field": "zone_id", "message": "Zona tidak ditemukan"}],
        )
    if name_taken(session, Camera, name):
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
    session.flush()
    result = camera_detail(camera, zone)
    session.commit()
    return result


def update_camera(
    session: Session,
    camera_id: int,
    *,
    name: str,
    stream_url: str,
    zone_id: int,
    is_active: bool,
) -> dict:
    camera = session.execute(
        select(Camera)
        .where(col(Camera.id) == camera_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if camera is None:
        raise AppError(404, "NOT_FOUND", "Kamera tidak ditemukan")
    zone = (
        session.execute(
            select(Zone)
            .where(col(Zone.id) == zone_id)
            .with_for_update(read=True, key_share=True)
            .execution_options(populate_existing=True)
        )
        .scalars()
        .first()
    )
    if zone is None or (not zone.is_active and zone_id != camera.zone_id):
        raise AppError(
            400,
            "VALIDATION_ERROR",
            "Zona tidak ditemukan",
            [{"field": "zone_id", "message": "Zona tidak ditemukan"}],
        )
    if name_taken(session, Camera, name, exclude_id=camera.id):
        raise AppError(409, "CONFLICT", "Nama kamera sudah dipakai")
    camera.name = name.strip()
    camera.stream_url = stream_url
    camera.zone_id = zone_id
    camera.is_active = is_active
    session.flush()
    result = camera_detail(camera, zone)
    session.commit()
    return result


def delete_camera(session: Session, camera_id: int) -> None:
    camera = session.execute(
        select(Camera)
        .where(col(Camera.id) == camera_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if camera is None:
        raise AppError(404, "NOT_FOUND", "Kamera tidak ditemukan")
    session.delete(camera)
    session.commit()

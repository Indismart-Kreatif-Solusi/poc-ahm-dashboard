from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.geometry import drawable_polygon
from app.core.time import to_wib
from app.models import Camera, Floor, Zone
from app.services import occupancy
from app.services.master import camera_status


def read_area_map(session: Session, *, floor_id: int | None, as_of: datetime) -> dict:
    stmt = select(Floor).where(col(Floor.is_active).is_(True))
    if floor_id is not None:
        stmt = stmt.where(col(Floor.id) == floor_id)
    floor = session.scalar(stmt.order_by(col(Floor.id)).limit(1))
    if floor is None:
        raise AppError(404, 'NOT_FOUND', 'Lantai tidak ditemukan')
    if not (floor.image_url and floor.image_url.strip() and floor.image_width and floor.image_height):
        raise AppError(404, 'NOT_FOUND', 'Denah lantai belum dikonfigurasi')
    assert floor.id is not None
    scope = (col(Zone.floor_id) == floor.id, col(Zone.is_active).is_(True))
    zone_stmt = (select(Zone).where(*scope, col(Zone.shape).is_not(None))
                 .order_by(col(Zone.sort_order), col(Zone.id)))
    mapped = [zone for zone in session.scalars(zone_stmt) if drawable_polygon(zone.shape)]
    counts = occupancy.current_counts(session, as_of=as_of, floor_id=floor.id) if mapped else {}
    zones = []
    for zone in mapped:
        assert zone.id is not None
        current = counts.get(zone.id, 0)
        pct = occupancy.utilization_pct(current, zone.capacity)
        zones.append({
            'id': zone.id, 'name': zone.name, 'current_count': current, 'capacity': zone.capacity,
            'utilization_pct': pct, 'status': occupancy.occupancy_status(pct),
            'shape': {'type': 'polygon', 'points': zone.shape},
        })
    # The FK, not intersection with the polygon, assigns the camera to this floor.
    camera_stmt = (select(Camera).join(Zone).where(*scope, col(Camera.position_x).is_not(None))
                   .order_by(func.length(col(Camera.code)), col(Camera.code)))
    cameras = [{'id': c.id, 'code': c.code, 'zone_id': c.zone_id, 'status': camera_status(c),
                'position': {'x': c.position_x, 'y': c.position_y}} for c in session.scalars(camera_stmt)]
    return {
        'floor': {'id': floor.id, 'name': floor.name},
        'floor_plan': {'image_url': floor.image_url, 'width': floor.image_width, 'height': floor.image_height},
        'updated_at': to_wib(as_of),
        'thresholds': {'warning_pct': occupancy.WARNING_PCT, 'critical_pct': occupancy.CRITICAL_PCT},
        'zones': zones, 'cameras': cameras,
    }

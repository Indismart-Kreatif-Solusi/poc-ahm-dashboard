from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.time import now_utc
from app.models import Camera, Detection, Zone
from app.services.master import camera_status
from app.services.periods import PeriodName, period_bounds


def camera_event_counts(
    session: Session,
    *,
    period: PeriodName,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None = None,
) -> list[dict]:
    if as_of is None:
        as_of = now_utc()
    start, end = period_bounds(
        period, start_date, end_date, as_of=as_of, clamp_end_to_as_of=True
    )
    camera_id = col(Detection.camera_id)
    detected_at = col(Detection.detected_at)
    count = select(camera_id, func.count().label("event_count")).where(
        detected_at >= start, detected_at < end
    )
    # A camera's current zone and the historical detection's zone can differ.
    if zone_id is not None:
        count = count.where(col(Detection.zone_id) == zone_id)
    counts = count.group_by(camera_id).subquery()
    current_zone = col(Camera.zone_id)
    attributed_zone = current_zone if zone_id is None else zone_id
    stmt = (
        select(Camera, col(Zone.id), col(Zone.name), counts.c.event_count)
        .select_from(Camera)
        .join(Zone, col(Zone.id) == attributed_zone)
        .outerjoin(counts, counts.c.camera_id == col(Camera.id))
    )
    if zone_id is not None:
        stmt = stmt.where(or_(current_zone == zone_id, counts.c.camera_id.is_not(None)))
    stmt = stmt.order_by(func.length(col(Camera.code)), col(Camera.code))

    result = []
    for camera, row_zone_id, zone_name, event_count in session.execute(stmt):
        result.append(
            {
                "camera": {
                    "id": camera.id,
                    "code": camera.code,
                    "name": camera.name,
                    "status": camera_status(camera),
                },
                "zone": {"id": row_zone_id, "name": zone_name},
                # Nothing seen by an offline camera is unknown, not zero.
                "event_count": event_count if event_count or camera_status(camera) == "offline" else 0,
            }
        )
    return result

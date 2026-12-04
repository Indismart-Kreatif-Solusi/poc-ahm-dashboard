from datetime import date, datetime, timedelta
from typing import Literal, assert_never

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.time import now_utc, wib_day, wib_day_bounds
from app.models import Camera, Detection, Zone
from app.services.master import camera_status

PeriodName = Literal[
    "live",
    "today",
    "yesterday",
    "last_7_days",
    "last_30_days",
    "this_month",
    "last_month",
    "custom",
]


def _bad_request(message: str, field: str) -> AppError:
    return AppError(
        400, "VALIDATION_ERROR", message, [{"field": field, "message": message}]
    )


def _period_bounds(
    period: PeriodName,
    start_date: date | None,
    end_date: date | None,
    as_of: datetime,
) -> tuple[datetime, datetime]:
    if period == "custom":
        if start_date is None or end_date is None:
            raise _bad_request(
                "start_date dan end_date wajib untuk period=custom", "period"
            )
        if start_date > end_date:
            raise _bad_request("start_date tidak boleh setelah end_date", "start_date")
        if (end_date - start_date).days >= 90:
            raise _bad_request("Rentang tanggal maksimal 90 hari", "end_date")
        if end_date == date.max:
            raise _bad_request("end_date di luar rentang kalender", "end_date")
        try:
            start = wib_day_bounds(start_date)[0]
        except OverflowError:
            raise _bad_request(
                "start_date di luar rentang kalender", "start_date"
            ) from None
        return start, wib_day_bounds(end_date)[1]

    today = wib_day(as_of)
    end_of_today = wib_day_bounds(today)[1]
    if period in ("live", "today"):
        return wib_day_bounds(today)
    if period == "yesterday":
        return wib_day_bounds(today - timedelta(days=1))
    if period == "last_7_days":
        return wib_day_bounds(today - timedelta(days=6))[0], end_of_today
    if period == "last_30_days":
        return wib_day_bounds(today - timedelta(days=29))[0], end_of_today
    if period == "this_month":
        return wib_day_bounds(today.replace(day=1))[0], end_of_today
    if period == "last_month":
        first_this_month = today.replace(day=1)
        first_last_month = (first_this_month - timedelta(days=1)).replace(day=1)
        return wib_day_bounds(first_last_month)[0], wib_day_bounds(first_this_month)[0]
    assert_never(period)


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
    start, end = _period_bounds(period, start_date, end_date, as_of)
    camera_id = col(Detection.camera_id)
    detected_at = col(Detection.detected_at)
    count = select(camera_id, func.count().label("event_count")).where(
        detected_at >= start, detected_at < min(end, as_of)
    )
    # A camera's current zone and the historical detection's zone can differ.
    if zone_id is not None:
        count = count.where(col(Detection.zone_id) == zone_id)
    counts = count.group_by(camera_id).subquery()
    current_zone = col(Camera.zone_id)
    attributed_zone = current_zone if zone_id is None else zone_id
    stmt = (
        select(Camera, col(Zone.id), col(Zone.name), func.coalesce(counts.c.event_count, 0))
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
                "event_count": event_count,
            }
        )
    return result

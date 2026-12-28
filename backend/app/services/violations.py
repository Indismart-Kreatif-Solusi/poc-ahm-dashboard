from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from typing import Literal

from sqlalchemy import ColumnElement, DateTime, Subquery, and_, func, or_, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.config import settings
from app.core import time
from app.core.errors import AppError
from app.models import Camera, Detection, Zone
from app.services.periods import Granularity, Period, resolve_period

ViolationPeriodName = Literal[
    "today", "yesterday", "last_7_days", "last_30_days", "this_month", "last_month", "custom"
]
TimeseriesPeriodName = Literal[ViolationPeriodName, "last_24_full_hours"]
GroupBy = Literal["type", "zone", "camera"]

_TYPE_LABELS = {
    "restricted_zone": "Masuk zona terlarang",
    "safety_line": "Lewat batas aman",
}
_PREVIOUS_LABELS: dict[ViolationPeriodName, str] = {
    "today": "kemarin",
    "yesterday": "2 hari lalu",
}
_IS_VIOLATION = col(Detection.kind) == "safe_zone_violation"
_IS_ENTRY = and_(col(Detection.kind) == "people_flow", col(Detection.direction) == "IN")
_STRIDES: dict[Granularity, timedelta] = {
    "15m": timedelta(minutes=15),
    "hour": timedelta(hours=1),
    "day": timedelta(days=1),
}
_DATE_BIN_ORIGIN = datetime.fromisoformat("2000-01-01T00:00:00+07:00")


def _zone_name(session: Session, zone_id: int | None) -> str | None:
    if zone_id is None:
        return None
    name = session.scalar(select(col(Zone.name)).where(col(Zone.id) == zone_id))
    if name is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    return name


def _scope(
    session: Session,
    *,
    period: ViolationPeriodName,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None,
    granularity: Granularity | None = None,
) -> tuple[datetime, Period, str | None]:
    now = time.now_utc() if as_of is None else as_of
    window = resolve_period(
        period, start_date, end_date, granularity, as_of=now, clamp_end_to_as_of=True
    )
    return now, window, _zone_name(session, zone_id)


def _window_filters(
    start: datetime, end: datetime, zone_id: int | None
) -> tuple[ColumnElement[bool], ...]:
    filters = (col(Detection.detected_at) >= start, col(Detection.detected_at) < end)
    if zone_id is not None:
        return (*filters, col(Detection.zone_id) == zone_id)
    return filters


def _rank_zones(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    zone_id: int | None,
    limit: int | None = None,
) -> list[tuple[int, str, int]]:
    detected_zone = col(Detection.zone_id)
    counts = (
        select(detected_zone, func.count().label("count"))
        .where(*_window_filters(start, end, zone_id), _IS_VIOLATION)
        .group_by(detected_zone)
        .subquery()
    )
    stmt = (
        select(counts.c.zone_id, col(Zone.name), counts.c.count)
        .join_from(counts, Zone, col(Zone.id) == counts.c.zone_id)
        .order_by(counts.c.count.desc(), counts.c.zone_id)
        .limit(limit)
    )
    return [(row_id, name, count) for row_id, name, count in session.execute(stmt)]


def _camera_counts(start: datetime, end: datetime, zone_id: int | None) -> Subquery:
    camera_id = col(Detection.camera_id)
    return (
        select(camera_id, func.count().label("count"))
        .where(*_window_filters(start, end, zone_id), _IS_VIOLATION)
        .group_by(camera_id)
        .subquery()
    )


def _top_camera(
    session: Session, window: Period, zone_id: int | None, zone_name: str | None
) -> dict:
    counts = _camera_counts(window.start, window.end, zone_id)
    stmt = (
        select(counts.c.camera_id, col(Camera.code), counts.c.count)
        .join_from(counts, Camera, col(Camera.id) == counts.c.camera_id)
        .order_by(counts.c.count.desc(), counts.c.camera_id)
        .limit(1)
    )
    if zone_name is None:
        camera_id, code, count, zone_name = session.execute(
            stmt.add_columns(col(Zone.name)).join(Zone, col(Zone.id) == col(Camera.zone_id))
        ).one()
    else:
        camera_id, code, count = session.execute(stmt).one()
    return {"id": camera_id, "code": code, "zone_name": zone_name, "count": count}


def _percentage(count: int, total: int) -> float:
    return float(round(Fraction(100 * count, total), 1)) if total else 0.0


def summary(
    session: Session,
    *,
    period: ViolationPeriodName,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None = None,
) -> dict:
    _, window, zone_name = _scope(
        session, period=period, start_date=start_date, end_date=end_date, zone_id=zone_id, as_of=as_of
    )
    restricted_type, safety_type = _TYPE_LABELS
    subtype = col(Detection.violation_type)
    restricted, safety, entries = session.execute(
        select(
            func.count().filter(_IS_VIOLATION, subtype == restricted_type),
            func.count().filter(_IS_VIOLATION, subtype == safety_type),
            func.count().filter(_IS_ENTRY),
        ).where(*_window_filters(window.start, window.end, zone_id), or_(_IS_VIOLATION, _IS_ENTRY))
    ).one()
    total = restricted + safety

    previous = None
    if window.previous_start is not None and window.previous_end is not None:
        previous = session.scalar(
            select(func.count()).where(
                *_window_filters(window.previous_start, window.previous_end, zone_id),
                _IS_VIOLATION,
            )
        )

    top_zone = top_camera = None
    if total:
        (row_id, name, count), = _rank_zones(
            session, start=window.start, end=window.end, zone_id=zone_id, limit=1
        )
        top_zone = {"id": row_id, "name": name, "count": count, "pct": _percentage(count, total)}
        top_camera = _top_camera(session, window, zone_id, zone_name)

    return {
        "total": total,
        "by_type": [
            {"type": key, "label": label, "count": count}
            for (key, label), count in zip(_TYPE_LABELS.items(), (restricted, safety), strict=True)
        ],
        "change_pct_vs_previous": round(100 * (total - previous) / previous, 1) if previous else None,
        "previous_label": _PREVIOUS_LABELS.get(period, "periode sebelumnya"),
        "top_zone": top_zone,
        "top_camera": top_camera,
        "rate_per_1000_entries": {
            "value": round(1000 * total / entries, 1) if entries else None,
            "violations": total,
            "entries": entries,
        },
    }


def _floor_bucket(at: datetime, stride: timedelta) -> datetime:
    return at - (at - _DATE_BIN_ORIGIN) % stride


def _bucket_counts(
    session: Session,
    start: datetime,
    end: datetime,
    zone_id: int | None,
    stride: timedelta,
    include_entries: bool,
) -> dict[datetime, tuple[int, int, int]]:
    bucket = func.date_bin(
        stride, col(Detection.detected_at), _DATE_BIN_ORIGIN, type_=DateTime(timezone=True)
    ).label("bucket_start")
    subtype = col(Detection.violation_type)
    restricted_type, safety_type = _TYPE_LABELS
    stmt = (
        select(
            bucket,
            func.count().filter(_IS_VIOLATION, subtype == restricted_type),
            func.count().filter(_IS_VIOLATION, subtype == safety_type),
        )
        .where(*_window_filters(start, end, zone_id))
        .group_by("bucket_start")
    )
    # Key by instant, not the database session's potentially repeated local hour.
    if include_entries:
        rows = session.execute(
            stmt.add_columns(func.count().filter(_IS_ENTRY)).where(or_(_IS_VIOLATION, _IS_ENTRY))
        )
        return {
            start.astimezone(UTC): (restricted, safety, entries)
            for start, restricted, safety, entries in rows
        }
    return {
        start.astimezone(UTC): (restricted, safety, 0)
        for start, restricted, safety in session.execute(stmt.where(_IS_VIOLATION))
    }


def timeseries(
    session: Session,
    *,
    period: TimeseriesPeriodName,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    granularity: Granularity | None,
    include_entries: bool,
    as_of: datetime | None = None,
) -> dict:
    if period == "last_24_full_hours":
        now = time.now_utc() if as_of is None else as_of
        for field, invalid, reason in (
            ("start_date", start_date is not None, "start_date tidak boleh digunakan"),
            ("end_date", end_date is not None, "end_date tidak boleh digunakan"),
            ("granularity", granularity not in (None, "hour"), "granularity harus hour"),
        ):
            if invalid:
                message = f"{reason} untuk period={period}"
                raise AppError(400, "VALIDATION_ERROR", message, [{"field": field, "message": message}])
        _zone_name(session, zone_id)
        granularity = "hour"
        stride = _STRIDES[granularity]
        end = _floor_bucket(now.astimezone(UTC), stride)
        start = end - 24 * stride
        cursor = start
    else:
        now, window, _ = _scope(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
            as_of=as_of,
            granularity=granularity,
        )
        start, end, granularity = window.start, window.end, window.granularity
        stride = _STRIDES[granularity]
        cursor = start
        if start < end:
            # Match the SQL grid even when the effective window starts inside a bucket.
            try:
                cursor = _floor_bucket(start, stride)
            except OverflowError:
                message = "start_date di luar rentang kalender"
                raise AppError(
                    400, "VALIDATION_ERROR", message, [{"field": "start_date", "message": message}]
                ) from None
    series = []
    period_total = peak_count = 0
    peak = None
    if start < end:
        counts = _bucket_counts(session, start, end, zone_id, stride, include_entries)
        night_shift = settings.violations_night_shift if granularity != "day" else None
        while cursor < end:
            restricted, safety, entries = counts.get(cursor, (0, 0, 0))
            total = restricted + safety
            bucket_at = time.to_wib(cursor)
            bucket_start = time.iso_rfc3339(bucket_at)
            shift = None
            if night_shift is not None:
                night_start, night_end = night_shift
                clock = bucket_at.time()
                in_night = (
                    night_start <= clock < night_end
                    if night_start < night_end
                    else clock >= night_start or clock < night_end
                )
                if in_night:
                    shift = "shift_night"
            bucket = {
                "bucket_start": bucket_start,
                "total": total,
                "by_type": {"restricted_zone": restricted, "safety_line": safety},
                "shift": shift,
            }
            if include_entries:
                bucket["entries"] = entries
            series.append(bucket)
            period_total += total
            if total > peak_count:
                peak_count = total
                peak = {"bucket_start": bucket_start, "count": total}
            cursor += stride

    rolling_start = now.astimezone(UTC) - timedelta(hours=24)
    last_24h_total = session.execute(
        select(func.count()).where(*_window_filters(rolling_start, now, zone_id), _IS_VIOLATION)
    ).scalar_one()
    ranked = (
        _rank_zones(session, start=start, end=end, zone_id=zone_id, limit=3)
        if period_total
        else []
    )
    return {
        "granularity": granularity,
        "series": series,
        "summary": {
            "last_24h_total": last_24h_total,
            "period_total": period_total,
            "peak": peak,
            "top_zones": [{"id": row_id, "name": name, "count": count} for row_id, name, count in ranked],
        },
    }


def _type_counts(
    session: Session, *, start: datetime, end: datetime, zone_id: int | None
) -> tuple[int, int]:
    restricted_type, safety_type = _TYPE_LABELS
    subtype = col(Detection.violation_type)
    restricted, safety = session.execute(
        select(
            func.count().filter(subtype == restricted_type),
            func.count().filter(subtype == safety_type),
        ).where(*_window_filters(start, end, zone_id), _IS_VIOLATION)
    ).one()
    return restricted, safety


def breakdown(
    session: Session,
    *,
    group_by: GroupBy,
    period: ViolationPeriodName,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None = None,
) -> dict:
    _, window, _ = _scope(
        session, period=period, start_date=start_date, end_date=end_date, zone_id=zone_id, as_of=as_of
    )
    start, end = window.start, window.end
    if group_by == "type":
        counts = _type_counts(session, start=start, end=end, zone_id=zone_id)
        groups = [
            (key, label, count)
            for (key, label), count in zip(_TYPE_LABELS.items(), counts, strict=True)
        ]
    elif group_by == "zone":
        groups = _rank_zones(session, start=start, end=end, zone_id=zone_id)
    else:
        camera_counts = _camera_counts(start, end, zone_id)
        stmt = (
            select(camera_counts.c.camera_id, col(Camera.code), camera_counts.c.count)
            .join_from(camera_counts, Camera, col(Camera.id) == camera_counts.c.camera_id)
            .order_by(camera_counts.c.count.desc(), camera_counts.c.camera_id)
        )
        groups = session.execute(stmt).all()

    total = sum(count for _, _, count in groups)
    return {
        "group_by": group_by,
        "total": total,
        "items": [
            {
                "key": key,
                "label": label,
                "count": count,
                "pct": _percentage(count, total),
            }
            for key, label, count in groups
        ],
    }

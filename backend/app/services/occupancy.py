"""Read model for the O1–O3 occupancy endpoints.

Occupancy resets every WIB midnight: a zone's current count is the clamped
net ``IN - OUT`` since 00:00 WIB. Peaks are computed event-by-event with
window functions (never from timeseries buckets), so they land on the exact
``detected_at`` of the event that reached the maximum.
"""

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.time import iso_wib, now_utc, to_wib, wib_day, wib_day_bounds
from app.models import Camera, Detection, Zone
from app.services import master
from app.services.master import camera_status
from app.services.periods import Granularity, resolve_period

WARNING_PCT = 85
CRITICAL_PCT = 90

_STATUS_LABELS = {"safe": "Aman", "warning": "Waspada", "critical": "Kritis"}

_STRIDES: dict[Granularity, timedelta] = {
    "15m": timedelta(minutes=15),
    "hour": timedelta(hours=1),
    "day": timedelta(days=1),
}
_INTERVALS = {"15m": "15 minutes", "hour": "1 hour", "day": "1 day"}

# WIB midnight origin: +07:00 is a whole number of 15m/hour strides, so
# date_bin buckets always align with the local wall clock.
_DATE_BIN_ORIGIN = text("timestamptz '2000-01-01 00:00:00+07'")


def occupancy_status(utilization_pct: float) -> str:
    if utilization_pct >= CRITICAL_PCT:
        return "critical"
    if utilization_pct >= WARNING_PCT:
        return "warning"
    return "safe"


def status_label(status: str) -> str:
    return _STATUS_LABELS[status]


def _utilization(current: int, capacity: int) -> float:
    if not capacity:
        return 0.0
    scaled = 100 * current
    pct = round(scaled / capacity, 1)
    # One-decimal rounding can cross a threshold only by landing on it.
    # Compare the unrounded ratio exactly before using that display value.
    if pct == CRITICAL_PCT and scaled < CRITICAL_PCT * capacity:
        return CRITICAL_PCT - 0.1
    if pct == WARNING_PCT and scaled < WARNING_PCT * capacity:
        return WARNING_PCT - 0.1
    return pct


def _change_pct(current: int, previous: int | None) -> float | None:
    if not previous:
        return None
    return round(100 * (current - previous) / previous, 1)


def _scan_start(start: datetime) -> datetime:
    """00:00 WIB on the day the period starts, used to seed daily state."""
    return wib_day_bounds(wib_day(start))[0]


def _floor(value: datetime, granularity: Granularity) -> datetime:
    if granularity == "day":
        return wib_day_bounds(wib_day(value))[0]
    local = to_wib(value)
    if granularity == "hour":
        floored = local.replace(minute=0, second=0, microsecond=0)
    else:
        floored = local.replace(
            minute=local.minute - local.minute % 15, second=0, microsecond=0
        )
    return floored.astimezone(UTC)


def current_counts(
    session: Session, *, as_of: datetime, zone_id: int | None = None
) -> dict[int, int]:
    """Per-zone clamped net people flow since 00:00 WIB of ``as_of``."""
    day_start = _scan_start(as_of)
    delta = func.sum(case((col(Detection.direction) == "IN", 1), else_=-1))
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    stmt = (
        select(col(Detection.zone_id), delta)
        .where(
            col(Detection.kind) == "people_flow",
            col(Detection.detected_at) >= day_start,
            col(Detection.detected_at) < as_of,
            col(Detection.zone_id).in_(active_zone_ids),
        )
        .group_by(col(Detection.zone_id))
    )
    if zone_id is not None:
        stmt = stmt.where(col(Detection.zone_id) == zone_id)
    return {zone: max(value, 0) for zone, value in session.execute(stmt)}


def _current_pair(
    session: Session,
    *,
    as_of: datetime,
    compare_at: datetime,
    zone_id: int | None = None,
) -> tuple[dict[int, int], dict[int, int]]:
    """Current counts at ``as_of`` and ``compare_at`` in one grouped query."""
    day_start = _scan_start(as_of)
    delta = case((col(Detection.direction) == "IN", 1), else_=-1)
    current_sum = func.coalesce(func.sum(delta), 0)
    previous_sum = func.coalesce(
        func.sum(delta).filter(col(Detection.detected_at) < compare_at), 0
    )
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    stmt = (
        select(col(Detection.zone_id), current_sum, previous_sum)
        .where(
            col(Detection.kind) == "people_flow",
            col(Detection.detected_at) >= day_start,
            col(Detection.detected_at) < as_of,
            col(Detection.zone_id).in_(active_zone_ids),
        )
        .group_by(col(Detection.zone_id))
    )
    if zone_id is not None:
        stmt = stmt.where(col(Detection.zone_id) == zone_id)
    current: dict[int, int] = {}
    previous: dict[int, int] = {}
    for zone, current_value, previous_value in session.execute(stmt):
        current[zone] = max(current_value, 0)
        previous[zone] = max(previous_value, 0)
    return current, previous


def flow_counts(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    zone_id: int | None = None,
) -> tuple[int, int]:
    """(entries, exits) for the half-open period ``[start, end)``."""
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    stmt = select(
        func.count().filter(col(Detection.direction) == "IN"),
        func.count().filter(col(Detection.direction) == "OUT"),
    ).where(
        col(Detection.kind) == "people_flow",
        col(Detection.detected_at) >= start,
        col(Detection.detected_at) < end,
        col(Detection.zone_id).in_(active_zone_ids),
    )
    if zone_id is not None:
        stmt = stmt.where(col(Detection.zone_id) == zone_id)
    entries, exits = session.execute(stmt).one()
    return entries, exits


def _pre_states(
    session: Session,
    *,
    scan_start: datetime,
    end: datetime,
    zone_id: int | None = None,
) -> dict[int, int]:
    """Clamped per-zone state just before ``end`` (i.e. at period ``start``)."""
    if end <= scan_start:
        return {}
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    delta = func.sum(case((col(Detection.direction) == "IN", 1), else_=-1))
    stmt = (
        select(col(Detection.zone_id), delta)
        .where(
            col(Detection.kind) == "people_flow",
            col(Detection.detected_at) >= scan_start,
            col(Detection.detected_at) < end,
            col(Detection.zone_id).in_(active_zone_ids),
        )
        .group_by(col(Detection.zone_id))
    )
    if zone_id is not None:
        stmt = stmt.where(col(Detection.zone_id) == zone_id)
    return {zone: max(value, 0) for zone, value in session.execute(stmt)}


def _total_peak_sql(zone_id: int | None) -> str:
    zone_clause = "\n      AND d.zone_id = :zone_id" if zone_id is not None else ""
    return f"""
WITH flow AS (
    SELECT d.id, d.detected_at, d.zone_id,
           (d.detected_at AT TIME ZONE 'Asia/Jakarta')::date AS day,
           CASE d.direction WHEN 'IN' THEN 1 ELSE -1 END AS delta
    FROM detections d
    WHERE d.kind = 'people_flow'
      AND d.detected_at >= :scan_start
      AND d.detected_at < :end
      AND d.zone_id IN (SELECT id FROM zones WHERE is_active){zone_clause}
),
zoned AS (
    SELECT *,
           GREATEST(SUM(delta) OVER (
               PARTITION BY zone_id, day ORDER BY detected_at, id
           ), 0) AS running
    FROM flow
),
effective AS (
    SELECT *,
           running - LAG(running, 1, 0) OVER (
               PARTITION BY zone_id, day ORDER BY detected_at, id
           ) AS eff
    FROM zoned
),
totals AS (
    SELECT detected_at, id,
           SUM(eff) OVER (
               PARTITION BY day ORDER BY detected_at, id
           ) AS total_running
    FROM effective
)
SELECT total_running, detected_at
FROM totals
WHERE detected_at >= :start
ORDER BY total_running DESC, detected_at ASC, id ASC
LIMIT 1
"""


def _zone_peak_sql(zone_id: int | None) -> str:
    zone_clause = "\n      AND d.zone_id = :zone_id" if zone_id is not None else ""
    return f"""
WITH flow AS (
    SELECT d.id, d.detected_at, d.zone_id,
           (d.detected_at AT TIME ZONE 'Asia/Jakarta')::date AS day,
           CASE d.direction WHEN 'IN' THEN 1 ELSE -1 END AS delta
    FROM detections d
    WHERE d.kind = 'people_flow'
      AND d.detected_at >= :scan_start
      AND d.detected_at < :end
      AND d.zone_id IN (SELECT id FROM zones WHERE is_active){zone_clause}
),
zoned AS (
    SELECT *,
           GREATEST(SUM(delta) OVER (
               PARTITION BY zone_id, day ORDER BY detected_at, id
           ), 0) AS running
    FROM flow
),
ranked AS (
    SELECT zone_id, running, detected_at, id,
           ROW_NUMBER() OVER (
               PARTITION BY zone_id
               ORDER BY running DESC, detected_at ASC, id ASC
           ) AS rn
    FROM zoned
    WHERE detected_at >= :start
)
SELECT zone_id, running, detected_at
FROM ranked
WHERE rn = 1
ORDER BY zone_id
"""


def _total_peak(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    zone_id: int | None = None,
) -> dict | None:
    if end <= start:
        return None
    scan_start = _scan_start(start)
    params: dict[str, datetime | int] = {
        "scan_start": scan_start,
        "start": start,
        "end": end,
    }
    if zone_id is not None:
        params["zone_id"] = zone_id
    row = session.execute(text(_total_peak_sql(zone_id)), params).first()
    pre = _pre_states(session, scan_start=scan_start, end=start, zone_id=zone_id)
    pre_total = sum(pre.values())
    if pre and (row is None or pre_total > row[0]):
        return {"count": pre_total, "at": iso_wib(start)}
    if row is None:
        return None
    count, detected_at = row
    return {"count": int(count), "at": iso_wib(detected_at)}


def _zone_peaks(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    zone_id: int | None = None,
) -> tuple[dict[int, dict], dict[int, int]]:
    peaks: dict[int, dict] = {}
    pre: dict[int, int] = {}
    if end <= start:
        return peaks, pre
    scan_start = _scan_start(start)
    params: dict[str, datetime | int] = {
        "scan_start": scan_start,
        "start": start,
        "end": end,
    }
    if zone_id is not None:
        params["zone_id"] = zone_id
    rows = session.execute(text(_zone_peak_sql(zone_id)), params).all()
    peaks = {
        zone: {"count": count, "at": iso_wib(detected_at)}
        for zone, count, detected_at in rows
    }
    pre = _pre_states(session, scan_start=scan_start, end=start, zone_id=zone_id)
    return peaks, pre


def _zone_cameras(session: Session, zone_ids: list[int]) -> dict[int, list[dict]]:
    result: dict[int, list[dict]] = {zone: [] for zone in zone_ids}
    if not zone_ids:
        return result
    stmt = (
        select(Camera)
        .where(col(Camera.zone_id).in_(zone_ids))
        .order_by(func.length(col(Camera.code)), col(Camera.code))
    )
    for camera in session.execute(stmt).scalars():
        result[camera.zone_id].append(
            {
                "id": camera.id,
                "code": camera.code,
                "status": camera_status(camera),
            }
        )
    return result


def _shares(currents: list[int], total: int) -> list[float]:
    """Largest-remainder shares in tenths of a percent, summing to 1000."""
    if total <= 0:
        return [0.0 for _ in currents]
    tenths = []
    remainders = []
    for index, value in enumerate(currents):
        numerator = value * 1000
        tenths.append(numerator // total)
        remainders.append((numerator % total, index))
    missing = 1000 - sum(tenths)
    for _, index in sorted(remainders, key=lambda item: (-item[0], item[1]))[:missing]:
        tenths[index] += 1
    return [value / 10 for value in tenths]


def _load_zone_rows(
    session: Session,
    *,
    as_of: datetime,
    start: datetime,
    end: datetime,
    zone_id: int | None,
    with_peaks: bool,
    with_cameras: bool = True,
    current: dict[int, int] | None = None,
) -> tuple[list[dict], dict]:
    zone_list = master.list_zones(session)
    if zone_id is not None:
        zone_list = [zone for zone in zone_list if zone.id == zone_id]
    if current is None:
        current = current_counts(session, as_of=as_of, zone_id=zone_id)
    zone_ids = [zone.id for zone in zone_list if zone.id is not None]
    cameras = _zone_cameras(session, zone_ids) if with_cameras else {}
    peaks: dict[int, dict] = {}
    pre: dict[int, int] = {}
    if with_peaks:
        peaks, pre = _zone_peaks(session, start=start, end=end, zone_id=zone_id)

    rows = []
    for zone in zone_list:
        zone_pk = zone.id
        assert zone_pk is not None
        value = current.get(zone_pk, 0)
        utilization = _utilization(value, zone.capacity)
        status = occupancy_status(utilization)
        peak = peaks.get(zone_pk)
        pre_count = pre.get(zone_pk)
        if pre_count is not None and (peak is None or pre_count > peak["count"]):
            peak = {"count": pre_count, "at": iso_wib(start)}
        rows.append(
            {
                "zone": master.zone_ref(zone),
                "capacity": zone.capacity,
                "current_count": value,
                "utilization_pct": utilization,
                "share_of_total_pct": 0.0,
                "status": status,
                "status_label": status_label(status),
                "peak": peak,
                "cameras": cameras.get(zone_pk, []),
            }
        )

    total_current = sum(row["current_count"] for row in rows)
    total_capacity = sum(row["capacity"] for row in rows)
    shares = _shares([row["current_count"] for row in rows], total_current)
    for row, share in zip(rows, shares, strict=True):
        row["share_of_total_pct"] = share

    # A stable sort keeps master.list_zones' (sort_order, id) for exact ties.
    rows.sort(key=lambda row: Fraction(-row["current_count"], row["capacity"]))
    meta = {
        "as_of": iso_wib(as_of),
        "total_current": total_current,
        "total_capacity": total_capacity,
    }
    return rows, meta


def summary(
    session: Session,
    *,
    period,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None = None,
) -> dict:
    now = as_of or now_utc()
    resolved = resolve_period(
        period,
        start_date,
        end_date,
        None,
        as_of=now,
        clamp_end_to_as_of=True,
    )
    compare_at = now - timedelta(minutes=15)
    previous_total = None
    if compare_at >= _scan_start(now):
        current, previous = _current_pair(
            session, as_of=now, compare_at=compare_at, zone_id=zone_id
        )
        previous_total = sum(previous.values())
    else:
        current = current_counts(session, as_of=now, zone_id=zone_id)
    rows, _ = _load_zone_rows(
        session,
        as_of=now,
        start=resolved.start,
        end=resolved.end,
        zone_id=zone_id,
        with_peaks=False,
        with_cameras=False,
        current=current,
    )

    current_total = sum(row["current_count"] for row in rows)
    capacity = sum(row["capacity"] for row in rows)
    utilization = _utilization(current_total, capacity)

    entries, exits = flow_counts(
        session, start=resolved.start, end=resolved.end, zone_id=zone_id
    )
    previous_entries = None
    if resolved.previous_start is not None and resolved.previous_end is not None:
        previous_entries, _ = flow_counts(
            session,
            start=resolved.previous_start,
            end=resolved.previous_end,
            zone_id=zone_id,
        )

    peak = _total_peak(
        session,
        start=resolved.start,
        end=resolved.end,
        zone_id=zone_id,
    )

    highest = (
        {
            "id": rows[0]["zone"]["id"],
            "name": rows[0]["zone"]["name"],
            "utilization_pct": rows[0]["utilization_pct"],
        }
        if rows
        else {"id": 0, "name": "-", "utilization_pct": 0.0}
    )
    over_threshold = [
        {
            "id": row["zone"]["id"],
            "name": row["zone"]["name"],
            "utilization_pct": row["utilization_pct"],
        }
        for row in rows
        if row["status"] != "safe"
    ]

    camera_totals = master.camera_counts(session, zone_id=zone_id)

    return {
        "as_of": iso_wib(now),
        "current_count": current_total,
        "capacity": capacity,
        "utilization_pct": utilization,
        "change_15m_pct": _change_pct(current_total, previous_total),
        "peak": peak,
        "highest_zone": highest,
        "entries": {
            "count": entries,
            "change_pct_vs_previous": _change_pct(entries, previous_entries),
        },
        "exits": {"count": exits},
        "zones_over_threshold": {
            "threshold_pct": WARNING_PCT,
            "count": len(over_threshold),
            "total_zones": len(rows),
            "zones": over_threshold,
        },
        "cameras": {
            "online": camera_totals["online"],
            "total": camera_totals["total"],
        },
    }


def zones(
    session: Session,
    *,
    period,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    as_of: datetime | None = None,
) -> tuple[list[dict], dict]:
    now = as_of or now_utc()
    resolved = resolve_period(
        period,
        start_date,
        end_date,
        None,
        as_of=now,
        clamp_end_to_as_of=True,
    )
    return _load_zone_rows(
        session,
        as_of=now,
        start=resolved.start,
        end=resolved.end,
        zone_id=zone_id,
        with_peaks=True,
    )


def _series(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    as_of: datetime,
    granularity: Granularity,
    zone_id: int | None = None,
) -> dict:
    scan_start = _scan_start(start)
    first = _floor(start, granularity)
    fallback_bucket = _floor(min(end, as_of), granularity)
    step = _STRIDES[granularity]

    bucket_starts = []
    bucket = scan_start
    while bucket < end:
        bucket_starts.append(bucket)
        bucket += step
    if not bucket_starts:
        bucket_starts = [fallback_bucket]

    flows: dict[datetime, dict[int, tuple[int, int]]] = {}
    if end > scan_start:
        bucket_expr = func.date_bin(
            text(f"interval '{_INTERVALS[granularity]}'"),
            col(Detection.detected_at),
            _DATE_BIN_ORIGIN,
        )
        active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
        stmt = (
            select(
                bucket_expr,
                col(Detection.zone_id),
                func.count().filter(col(Detection.direction) == "IN"),
                func.count().filter(col(Detection.direction) == "OUT"),
            )
            .where(
                col(Detection.kind) == "people_flow",
                col(Detection.detected_at) >= scan_start,
                col(Detection.detected_at) < end,
                col(Detection.zone_id).in_(active_zone_ids),
            )
            .group_by(bucket_expr, col(Detection.zone_id))
        )
        if zone_id is not None:
            stmt = stmt.where(col(Detection.zone_id) == zone_id)
        for bucket_start, zone, ins, outs in session.execute(stmt):
            if not isinstance(bucket_start, datetime):
                continue
            key = bucket_start.astimezone(UTC)
            flows.setdefault(key, {})[zone] = (ins, outs)

    net: dict[int, int] = {}
    previous_day = None
    series = []
    for bucket in bucket_starts:
        day = wib_day(bucket)
        if day != previous_day:
            net.clear()
            previous_day = day
        ins_total = 0
        outs_total = 0
        for zone, (ins, outs) in flows.get(bucket, {}).items():
            net[zone] = net.get(zone, 0) + ins - outs
            ins_total += ins
            outs_total += outs
        if bucket >= first:
            series.append(
                {
                    "bucket_start": iso_wib(bucket),
                    "in": ins_total,
                    "out": outs_total,
                    "occupancy": sum(max(value, 0) for value in net.values()),
                }
            )

    if not series:
        series = [
            {
                "bucket_start": iso_wib(fallback_bucket),
                "in": 0,
                "out": 0,
                "occupancy": 0,
            }
        ]
    return {
        "granularity": granularity,
        "now": iso_wib(as_of),
        "series": series,
    }


def timeseries(
    session: Session,
    *,
    period,
    start_date: date | None,
    end_date: date | None,
    zone_id: int | None,
    granularity: Granularity | None,
    as_of: datetime | None = None,
) -> dict:
    now = as_of or now_utc()
    resolved = resolve_period(
        period,
        start_date,
        end_date,
        granularity,
        as_of=now,
        clamp_end_to_as_of=True,
    )
    return _series(
        session,
        start=resolved.start,
        end=resolved.end,
        as_of=now,
        granularity=resolved.granularity,
        zone_id=zone_id,
    )
"""Read model for the O1–O3 occupancy endpoints.

Occupancy follows the rule in ``people_flow``: zones each count from their own
quietest point, the area from the one its zones share. The period only selects
flows and peaks. Peaks are evaluated per instant, not per bucket; if the count
at the start of the period beats them all, it is reported at that start.
"""

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.time import iso_rfc3339, now_utc, to_wib, wib_day, wib_day_bounds
from app.models import Camera, Detection, Zone
from app.services import master
from app.services.master import camera_status
from app.services.people_flow import (
    AREA,
    HOUR,
    WINDOW,
    Flow,
    counts_at,
    hour_start,
    load_flows,
    load_peaks,
    spans,
)
from app.services.periods import Granularity, PeriodName, resolve_period

WARNING_PCT = 85
CRITICAL_PCT = 90

_STATUS_LABELS = {"safe": "Aman", "warning": "Waspada", "critical": "Kritis"}

_STRIDES: dict[Granularity, timedelta] = {
    "15m": timedelta(minutes=15),
    "hour": HOUR,
}


def occupancy_status(utilization_pct: float) -> str:
    if utilization_pct >= CRITICAL_PCT:
        return "critical"
    if utilization_pct >= WARNING_PCT:
        return "warning"
    return "safe"


def status_label(status: str) -> str:
    return _STATUS_LABELS[status]


def utilization_pct(current: int, capacity: int) -> float:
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


def current_counts(
    session: Session, *, as_of: datetime, zone_id: int | None = None, floor_id: int | None = None
) -> dict[int, int]:
    """People inside each active zone just before ``as_of``."""
    flows = load_flows(
        session, spans(as_of, as_of), by_zone=True, zone_id=zone_id, floor_id=floor_id
    )
    return {zone: counts_at(buckets, [as_of])[0] for zone, buckets in flows.items()}


def area_count(session: Session, *, as_of: datetime, zone_id: int | None = None) -> int:
    """People inside the whole scope just before ``as_of``.

    Zones are netted first: people can enter at one gate and leave at another.
    """
    flows = load_flows(session, spans(as_of, as_of), by_zone=False, zone_id=zone_id)
    return counts_at(flows.get(AREA, []), [as_of])[0]


def _count_before(
    session: Session, flows: list[Flow], *, as_of: datetime, zone_id: int | None
) -> int:
    """``area_count`` at an earlier instant, re-reading only the hour it cuts through."""
    hour = hour_start(as_of)
    midnight = wib_day_bounds(wib_day(as_of))[0]
    cut = load_flows(session, [(midnight, hour, as_of)], by_zone=False, zone_id=zone_id)
    earlier = [flow for flow in flows if flow.start < hour]
    # Read on its own, that hour starts from level 0 instead of the running level.
    level = sum(flow.ins - flow.outs for flow in earlier)
    last = [flow._replace(low=flow.low + level, high=flow.high + level) for flow in cut.get(AREA, [])]
    return counts_at(earlier + last, [as_of])[0]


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


def _peak(peak: tuple[int, datetime] | None) -> dict | None:
    if peak is None:
        return None
    count, reached_at = peak
    return {"count": count, "at": to_wib(reached_at).isoformat()}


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
    """Allocate 100% in tenths by largest remainder; return zeros for nonpositive totals."""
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
    with_details: bool,
    total_current: int | None = None,
) -> tuple[list[dict], dict]:
    zone_list = master.list_zones(session)
    if zone_id is not None:
        zone_list = [zone for zone in zone_list if zone.id == zone_id]
    flows = None
    if with_details and end == as_of:
        flows = load_flows(session, spans(start, end), by_zone=True, zone_id=zone_id)
        current = {zone: counts_at(buckets, [as_of])[0] for zone, buckets in flows.items()}
    else:
        current = current_counts(session, as_of=as_of, zone_id=zone_id)
    if total_current is None:
        total_current = area_count(session, as_of=as_of, zone_id=zone_id)
    cameras: dict[int, list[dict]] = {}
    peaks: dict[int, tuple[int, datetime]] = {}
    if with_details:
        cameras = _zone_cameras(session, [zone.id for zone in zone_list if zone.id is not None])
        peaks = load_peaks(
            session, start=start, end=end, by_zone=True, zone_id=zone_id, flows_by_scope=flows
        )

    rows = []
    for zone in zone_list:
        zone_pk = zone.id
        assert zone_pk is not None
        value = current.get(zone_pk, 0)
        utilization = utilization_pct(value, zone.capacity)
        status = occupancy_status(utilization)
        rows.append(
            {
                "zone": master.zone_ref(zone),
                "capacity": zone.capacity,
                "current_count": value,
                "utilization_pct": utilization,
                "share_of_total_pct": 0.0,
                "status": status,
                "status_label": status_label(status),
                "peak": _peak(peaks.get(zone_pk)),
                "cameras": cameras.get(zone_pk, []),
            }
        )

    total_capacity = sum(row["capacity"] for row in rows)
    if with_details:
        counts = [row["current_count"] for row in rows]
        shares = _shares(counts, sum(counts))
        for row, share in zip(rows, shares, strict=True):
            row["share_of_total_pct"] = share

    # A stable sort keeps master.list_zones' (sort_order, id) for exact ties.
    rows.sort(key=lambda row: Fraction(-row["current_count"], row["capacity"]))
    meta = {
        "as_of": to_wib(as_of).isoformat(),
        "total_current": total_current,
        "total_capacity": total_capacity,
    }
    return rows, meta


def summary(
    session: Session,
    *,
    period: PeriodName,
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
    earlier = now - timedelta(minutes=15)
    flows = None
    total_current = None
    if resolved.end == now:
        flows = load_flows(
            session, spans(min(resolved.start, earlier), now), by_zone=False, zone_id=zone_id
        )
        area = flows.get(AREA, [])
        total_current = counts_at(area, [now])[0]
        previous_total = _count_before(session, area, as_of=earlier, zone_id=zone_id)
    else:
        previous_total = area_count(session, as_of=earlier, zone_id=zone_id)
    rows, meta = _load_zone_rows(
        session,
        as_of=now,
        start=resolved.start,
        end=resolved.end,
        zone_id=zone_id,
        with_details=False,
        total_current=total_current,
    )

    current_total = meta["total_current"]
    capacity = meta["total_capacity"]
    utilization = utilization_pct(current_total, capacity)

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

    peaks = load_peaks(
        session, start=resolved.start, end=resolved.end, by_zone=False, zone_id=zone_id,
        flows_by_scope=flows,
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
        "as_of": meta["as_of"],
        "current_count": current_total,
        "capacity": capacity,
        "utilization_pct": utilization,
        "change_15m_pct": _change_pct(current_total, previous_total),
        "peak": _peak(peaks.get(AREA)),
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
    period: PeriodName,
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
        with_details=True,
    )


def _series(
    session: Session,
    *,
    start: datetime,
    end: datetime,
    as_of: datetime,
    granularity: Granularity,
    zone_id: int | None = None,
    include_midnight: bool = False,
) -> dict:
    """Dense buckets from ``start``, which is a WIB midnight."""
    end = end.astimezone(UTC)
    step = _STRIDES.get(granularity)
    flows = load_flows(
        session, spans(start, end), by_zone=False, step=step or HOUR, zone_id=zone_id
    ).get(AREA, [])

    # One UTC grid per Jakarta date, shared with the flow buckets.
    buckets = []
    day, day_end = wib_day(start), start
    while day_end < end:
        opens, day_end = wib_day_bounds(day)
        limit = min(day_end, end)
        while opens < limit:
            closes = min(opens + step, limit) if step else limit
            buckets.append((opens, closes))
            opens = closes
        day += timedelta(days=1)

    series = []
    counts = counts_at(flows, [closes for _, closes in buckets])
    inside_period = iter([flow for flow in flows if flow.start >= start])
    flow = next(inside_period, None)
    for (opens, closes), count in zip(buckets, counts, strict=True):
        ins = outs = 0
        while flow is not None and flow.start < closes:
            ins += flow.ins
            outs += flow.outs
            flow = next(inside_period, None)
        series.append(
            {"bucket_start": iso_rfc3339(to_wib(opens)), "in": ins, "out": outs, "occupancy": count}
        )

    if include_midnight or not series:
        cutoff = min(end, as_of)
        midnight = wib_day_bounds(wib_day(cutoff))[0]
        stride = step or WINDOW
        series.append(
            {
                "bucket_start": iso_rfc3339(to_wib(midnight + (cutoff - midnight) // stride * stride)),
                "in": 0,
                "out": 0,
                "occupancy": area_count(session, as_of=cutoff, zone_id=zone_id),
            }
        )
    return {
        "granularity": granularity,
        "now": iso_rfc3339(to_wib(as_of), timespec="auto"),
        "series": series,
    }


def timeseries(
    session: Session,
    *,
    period: PeriodName,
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
    today = wib_day(now)
    tracks_today = resolved.name not in ("yesterday", "last_month")
    if resolved.name == "custom":
        tracks_today = end_date is not None and end_date >= today
    return _series(
        session,
        start=resolved.start,
        end=resolved.end,
        as_of=now,
        granularity=resolved.granularity,
        zone_id=zone_id,
        include_midnight=tracks_today and now == wib_day_bounds(today)[0],
    )
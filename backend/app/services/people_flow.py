"""People-flow buckets and the occupancy rule built on them.

People inside = the running ``IN - OUT`` minus its lowest value since the start
of the same hour one day earlier. The quietest moment counts as empty, so
nobody has to know when that is, and camera misses cannot pile up for days.
"""

from collections import deque
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import DateTime, column, func, select, text, values
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.time import wib_day, wib_day_bounds
from app.models import Detection, Zone

AREA = 0  # scope key for all zones netted together; zone ids start at 1
HOUR = timedelta(hours=1)
WINDOW = timedelta(hours=24)

Span = tuple[datetime, datetime, datetime]  # bucket grid origin, from, to

BucketFlows = dict[datetime, dict[int, tuple[int, int]]]


class Flow(NamedTuple):
    """One bucket with crossings; levels are the running ``IN - OUT`` after an instant."""

    start: datetime
    ins: int
    outs: int
    low: int
    high: int
    rise: int  # largest climb from an earlier level within the bucket


def hour_start(value: datetime) -> datetime:
    midnight = wib_day_bounds(wib_day(value))[0]
    return midnight + (value - midnight) // HOUR * HOUR


def spans(start: datetime, end: datetime) -> list[Span]:
    """Ranges to read for occupancy in ``[start, end]``, one day before it included.

    Each range has one bucket grid; a new one starts only where Jakarta's offset changed.
    """
    try:
        cursor = hour_start(start) - WINDOW
    except OverflowError:
        cursor = start
    result: list[Span] = []
    while cursor < end:
        midnight, tomorrow = wib_day_bounds(wib_day(cursor))
        upto = min(tomorrow, end)
        if result and not (midnight - result[-1][0]) % WINDOW:
            result[-1] = (*result[-1][:2], upto)
        else:
            result.append((midnight, cursor, upto))
        cursor = upto
    return result


def _active_zones(
    zone_id: int | None, floor_id: int | None = None, zone_ids: list[int] | None = None
) -> tuple[str, dict]:
    query, params = "SELECT id FROM zones WHERE is_active", {}
    if zone_id is not None:
        query += " AND id = :zone_id"
        params["zone_id"] = zone_id
    if floor_id is not None:
        query += " AND floor_id = :floor_id"
        params["floor_id"] = floor_id
    if zone_ids is not None:
        query += " AND id = ANY(:zone_ids)"
        params["zone_ids"] = zone_ids
    return query, params


def load_flows(
    session: Session,
    ranges: Sequence[Span],
    *,
    by_zone: bool,
    step: timedelta = HOUR,
    zone_id: int | None = None,
    floor_id: int | None = None,
    zone_ids: list[int] | None = None,
) -> dict[int, list[Flow]]:
    """Ascending buckets per active zone, or under ``AREA`` for all of them together."""
    if not ranges:
        return {}
    active, params = _active_zones(zone_id, floor_id, zone_ids)
    params["step"] = step
    scope = "zone_id" if by_zone else str(AREA)
    # Joining a list of days instead makes PostgreSQL scan the whole table.
    branches = []
    for index, (origin, start, end) in enumerate(ranges):
        params |= {f"origin{index}": origin, f"start{index}": start, f"end{index}": end}
        branches.append(f"""
    SELECT {scope} AS scope, detected_at AS at,
           date_bin(:step, detected_at, :origin{index}) AS bucket,
           CASE direction WHEN 'IN' THEN 1 ELSE -1 END AS delta
    FROM detections
    WHERE kind = 'people_flow' AND zone_id IN ({active})
      AND detected_at >= :start{index} AND detected_at < :end{index}""")
    # Default RANGE frames give crossings at one instant a single level.
    stmt = text(f"""
WITH flow AS ({" UNION ALL ".join(branches)}
),
run AS (
    SELECT *, SUM(delta) OVER (PARTITION BY scope ORDER BY bucket, at) AS level FROM flow
),
seen AS (
    SELECT *, MIN(level) OVER (PARTITION BY scope, bucket ORDER BY at) AS low FROM run
)
SELECT scope, bucket,
       COUNT(*) FILTER (WHERE delta = 1), COUNT(*) FILTER (WHERE delta = -1),
       MIN(level), MAX(level), MAX(level - low)
FROM seen
GROUP BY scope, bucket
ORDER BY scope, bucket
""")
    flows: dict[int, list[Flow]] = {}
    for key, bucket, *counts in session.execute(stmt, params):
        flows.setdefault(key, []).append(Flow(bucket.astimezone(UTC), *counts))
    return flows


class _Meter:
    """The running level, and the lowest level still inside the window."""

    def __init__(self) -> None:
        self.level = 0
        self._lows: deque[tuple[datetime, int]] = deque()  # ascending in both

    def quietest(self, at: datetime) -> int:
        since = hour_start(at)
        while self._lows and since - self._lows[0][0] > WINDOW:
            self._lows.popleft()
        return min(self.level, self._lows[0][1]) if self._lows else self.level

    def add(self, flow: Flow) -> None:
        # The level a bucket opens with counts too, not only those after a crossing.
        low = min(self.level, flow.low)
        while self._lows and self._lows[-1][1] >= low:
            self._lows.pop()
        self._lows.append((flow.start, low))
        self.level += flow.ins - flow.outs


def counts_at(flows: Sequence[Flow], times: Iterable[datetime]) -> list[int]:
    """People inside just before each of the ascending ``times``.

    Each time is a bucket boundary, or the cutoff the flows were read up to.
    """
    meter, index, counts = _Meter(), 0, []
    for at in times:
        while index < len(flows) and flows[index].start < at:
            meter.add(flows[index])
            index += 1
        counts.append(meter.level - meter.quietest(at))
    return counts


def load_peaks(
    session: Session, *, start: datetime, end: datetime, by_zone: bool, zone_id: int | None = None
) -> dict[int, tuple[int, datetime]]:
    """Most people inside during ``[start, end)`` per scope, and when that was first reached."""
    peaks: dict[int, tuple[int, datetime]] = {}
    for scope, flows in load_flows(
        session, spans(start, end), by_zone=by_zone, zone_id=zone_id
    ).items():
        meter = _Meter()
        best: tuple[int, Flow, int, int] | None = None
        for flow in flows:
            quietest = meter.quietest(flow.start)
            count = max(flow.rise, flow.high - quietest)
            if flow.start >= start and (best is None or count > best[0]):
                best = (count, flow, meter.level, quietest)
            meter.add(flow)
        opening = counts_at(flows, [start])[0]
        if best is not None and best[0] >= opening:
            count, flow, level, quietest = best
            peaks[scope] = count, _first_reached(
                session, count, level=level, quietest=quietest, start=flow.start,
                end=min(flow.start + HOUR, end), zone_id=scope if by_zone else zone_id,
            )
        elif opening:
            peaks[scope] = opening, start
    return peaks


def _first_reached(
    session: Session, count: int, *,
    level: int, quietest: int, start: datetime, end: datetime, zone_id: int | None,
) -> datetime:
    """Replay one bucket, given the levels it opens with, up to its peak."""
    active, params = _active_zones(zone_id)
    stmt = text(f"""
SELECT detected_at, SUM(CASE direction WHEN 'IN' THEN 1 ELSE -1 END)
FROM detections
WHERE kind = 'people_flow' AND zone_id IN ({active})
  AND detected_at >= :start AND detected_at < :end
GROUP BY detected_at
ORDER BY detected_at
""")
    for at, delta in session.execute(stmt, {**params, "start": start, "end": end}):
        level += delta
        quietest = min(quietest, level)
        if level - quietest == count:
            return at
    raise AssertionError("a bucket must contain its own peak")


def load_bucket_flows(
    session: Session,
    *,
    day_ranges: list[tuple[datetime, datetime]],
    end: datetime,
    step: timedelta | None,
    zone_id: int | None = None,
) -> BucketFlows:
    """Read active-zone flows on sorted, disjoint WIB days, excluding ``end``.

    Buckets use UTC keys; ``step=None`` groups each day into one bucket.
    """
    if not day_ranges:
        return {}

    days = values(
        column("day_start", DateTime(timezone=True)),
        column("day_end", DateTime(timezone=True)),
        name="days",
    ).data(day_ranges)
    detected_at = col(Detection.detected_at)
    zone = col(Detection.zone_id)
    origin = days.c.day_start
    bucket_expr = origin if step is None else func.date_bin(step, detected_at, origin)
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    stmt = (
        select(
            bucket_expr,
            zone,
            func.count().filter(col(Detection.direction) == "IN"),
            func.count().filter(col(Detection.direction) == "OUT"),
        )
        .select_from(Detection)
        .join(days, (detected_at >= origin) & (detected_at < days.c.day_end))
        .where(
            col(Detection.kind) == "people_flow",
            detected_at >= day_ranges[0][0],
            detected_at < end,
            zone.in_(active_zone_ids),
        )
        .group_by(bucket_expr, zone)
    )
    if zone_id is not None:
        stmt = stmt.where(zone == zone_id)

    flows: BucketFlows = {}
    for bucket_start, zone_pk, ins, outs in session.execute(stmt):
        bucket_start = bucket_start.astimezone(UTC)
        bucket = flows.get(bucket_start)
        if bucket is None:
            flows[bucket_start] = bucket = {}
        bucket[zone_pk] = (ins, outs)
    return flows

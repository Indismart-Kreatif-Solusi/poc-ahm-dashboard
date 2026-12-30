"""People-flow buckets and the occupancy rule built on them.

People inside = the running ``IN - OUT`` minus its lowest value since the start
of the same hour one day earlier. The quietest moment counts as empty, so
nobody has to know when that is, and camera misses cannot pile up for days.
"""

from collections import deque
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.time import wib_day, wib_day_bounds

AREA = 0  # scope key for all zones netted together; zone ids start at 1
HOUR = timedelta(hours=1)
WINDOW = timedelta(hours=24)
QUIET_DAYS = 7  # a zone starts afresh after this many in a row
PROBED_DAYS = 28 + QUIET_DAYS  # back to the oldest sample day, and the quiet days before it

Span = tuple[datetime, datetime, datetime]  # bucket grid origin, from, to


class Flow(NamedTuple):
    """One bucket with crossings; levels are the running ``IN - OUT`` after an instant."""

    start: datetime
    ins: int
    outs: int
    low: int
    high: int
    rise: int  # largest climb from an earlier level within the bucket


@lru_cache(maxsize=4096)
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


def _active_zones(zone_id: int | None, floor_id: int | None = None) -> tuple[str, dict]:
    query, params = "SELECT id FROM zones WHERE is_active", {}
    if zone_id is not None:
        query += " AND id = :zone_id"
        params["zone_id"] = zone_id
    if floor_id is not None:
        query += " AND floor_id = :floor_id"
        params["floor_id"] = floor_id
    return query, params


def recording_since(session: Session, day: date, *, zone_id: int | None = None) -> dict[int, date]:
    """The day each active zone started recording, as known before ``day``.

    A zone starts at its first crossing, and afresh at the first one after seven or more
    WIB days without any. Zones that never recorded before ``day`` are absent.

    A start more than four weeks back may be inexact: crossings between the first one and
    the probed days are not seen. Every sample day is later, so all of them count either way.
    """
    starts, ends = zip(
        *(wib_day_bounds(day - timedelta(days=n)) for n in range(PROBED_DAYS, 0, -1)), strict=True
    )
    active, params = _active_zones(zone_id)
    # The first range finds the first crossing before the probed days, the others each day's first.
    params |= {
        "starts": [datetime.min.replace(tzinfo=UTC), *starts], "ends": [starts[0], *ends],
    }
    # One index lookup per zone and range; grouping by day would read every crossing. Compared
    # as pairs, only the index by zone fits: the one by time reads all zones to find a quiet one empty.
    stmt = text(f"""
SELECT zone.id, crossing.detected_at
FROM ({active}) AS zone
CROSS JOIN unnest(:starts, :ends) AS probe (since, until)
CROSS JOIN LATERAL (
    SELECT detected_at FROM detections
    WHERE kind = 'people_flow'
      AND (zone_id, detected_at) >= (zone.id, probe.since)
      AND (zone_id, detected_at) < (zone.id, probe.until)
    ORDER BY zone_id, detected_at LIMIT 1
) AS crossing
ORDER BY zone.id, crossing.detected_at
""")
    # Ascending per zone, so the last restart wins.
    since: dict[int, date] = {}
    latest: dict[int, date] = {}
    for zone, at in session.execute(stmt, params):
        recorded = wib_day(at)
        if zone not in since or (recorded - latest[zone]).days > QUIET_DAYS:
            since[zone] = recorded
        latest[zone] = recorded
    return since


def load_flows(
    session: Session,
    ranges: Sequence[Span],
    *,
    by_zone: bool,
    step: timedelta = HOUR,
    zone_id: int | None = None,
    floor_id: int | None = None,
) -> dict[int, list[Flow]]:
    """Ascending buckets per active zone, or under ``AREA`` for all of them together."""
    if not ranges:
        return {}
    active, params = _active_zones(zone_id, floor_id)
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

    def high(self, flow: Flow) -> int:
        """Most people inside right after a crossing of the bucket to add next."""
        return max(flow.rise, flow.high - self.quietest(flow.start))

    def add(self, flow: Flow) -> None:
        # The level a bucket opens with counts too, not only those after a crossing.
        low = min(self.level, flow.low)
        while self._lows and self._lows[-1][1] >= low:
            self._lows.pop()
        self._lows.append((flow.start, low))
        self.level += flow.ins - flow.outs


def counts_and_highs(flows: Sequence[Flow], times: Iterable[datetime]) -> list[tuple[int, int]]:
    """People inside just before each of the ascending ``times``, and the most since the previous one.

    Each time is a bucket boundary, or the cutoff the flows were read up to. The most
    includes the previous time's own count; the first one has no meaning.
    """
    meter, index, count, result = _Meter(), 0, 0, []
    for at in times:
        high = count
        while index < len(flows) and flows[index].start < at:
            high = max(high, meter.high(flows[index]))
            meter.add(flows[index])
            index += 1
        count = meter.level - meter.quietest(at)
        result.append((count, high))
    return result


def counts_at(flows: Sequence[Flow], times: Iterable[datetime]) -> list[int]:
    """People inside just before each of the ascending ``times``, as in ``counts_and_highs``."""
    return [count for count, _ in counts_and_highs(flows, times)]


def load_peaks(
    session: Session, *, start: datetime, end: datetime, by_zone: bool, zone_id: int | None = None,
    flows_by_scope: dict[int, list[Flow]] | None = None,
) -> dict[int, tuple[int, datetime]]:
    """Most people inside during ``[start, end)`` per scope, and when that was first reached.

    Pass ``flows_by_scope`` when hourly flows up to ``end`` are already loaded.
    """
    if flows_by_scope is None:
        flows_by_scope = load_flows(session, spans(start, end), by_zone=by_zone, zone_id=zone_id)
    peaks: dict[int, tuple[int, datetime]] = {}
    for scope, flows in flows_by_scope.items():
        meter = _Meter()
        best: tuple[int, Flow, int, int] | None = None
        for flow in flows:
            count = meter.high(flow)
            if flow.start >= start and (best is None or count > best[0]):
                best = (count, flow, meter.level, meter.quietest(flow.start))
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

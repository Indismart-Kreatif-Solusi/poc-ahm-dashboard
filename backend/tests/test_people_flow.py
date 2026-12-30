"""The occupancy rule: running ``IN - OUT`` minus its lowest value in the window."""

import random
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import insert, text

from app.models import Detection
from app.services.people_flow import (
    AREA,
    HOUR,
    WINDOW,
    Flow,
    counts_at,
    hour_start,
    load_bucket_flows,
    load_flows,
    load_peaks,
    spans,
)

WIB = ZoneInfo("Asia/Jakarta")
DAY = date(2026, 3, 15)


def at(hour: int, minute: int = 0, *, days_ago: int = 0) -> datetime:
    return datetime.combine(DAY - timedelta(days=days_ago), time(hour, minute), tzinfo=WIB).astimezone(UTC)


def test_load_flows_excludes_gaps_cutoff_inactive_zones_and_violations(
    session, zone_factory, camera_factory, detection_factory
):
    first, last = at(0, days_ago=3), at(0)
    day = timedelta(days=1)
    ranges = [(first, first, first + day), (last, last, at(1, 30))]
    zone, other, inactive = zone_factory(), zone_factory(), zone_factory(is_active=False)
    camera = camera_factory(other)  # Historical detections keep their own zone.
    for place, stamp, direction in (
        (zone, first + HOUR, "OUT"), (zone, first + HOUR + timedelta(minutes=5), "IN"),
        (zone, first + HOUR + timedelta(minutes=6), "IN"), (other, first + HOUR, "IN"),
        (inactive, first + HOUR, "IN"), (zone, first + day, "IN"),
        (zone, at(1, 15), "OUT"), (zone, at(1, 30), "IN"),
    ):
        detection_factory(place, camera, detected_at=stamp, direction=direction)
    detection_factory(
        zone, camera, detected_at=at(1), kind="safe_zone_violation",
        direction=None, violation_type="restricted_zone",
    )
    session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))

    assert load_flows(session, ranges, by_zone=True) == {
        zone.id: [Flow(first + HOUR, 2, 1, -1, 1, 2), Flow(at(1), 0, 1, 0, 0, 0)],
        other.id: [Flow(first + HOUR, 1, 0, 1, 1, 0)],
    }
    # The OUT and the other zone's IN share an instant, so the area never dips.
    assert load_flows(session, ranges, by_zone=False) == {
        AREA: [Flow(first + HOUR, 3, 1, 0, 2, 2), Flow(at(1), 0, 1, 1, 1, 0)],
    }
    assert load_flows(session, ranges, by_zone=True, zone_id=other.id).keys() == {other.id}


def test_missed_exits_fade_once_the_lowest_point_moves(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for _ in range(3):
        detection_factory(zone, camera, detected_at=at(8, days_ago=1), direction="IN")
    detection_factory(zone, camera, detected_at=at(17, days_ago=1), direction="OUT")

    def count(cutoff: datetime) -> int:
        flows = load_flows(session, spans(cutoff, cutoff), by_zone=True)
        return counts_at(flows.get(zone.id, []), [cutoff])[0]

    assert [count(at(17, 1, days_ago=1)), count(at(0)), count(at(8, 59)), count(at(9))] == [2, 2, 2, 0]


@pytest.mark.parametrize("order", [("IN", "OUT"), ("OUT", "IN")])
def test_crossings_at_one_instant_add_nobody(session, zone_factory, camera_factory, detection_factory, order):
    zone = zone_factory()
    camera = camera_factory(zone)
    for direction in order:  # Nobody inside: one arrives while one leaves.
        detection_factory(zone, camera, detected_at=at(7), direction=direction)
    for _ in range(10):
        detection_factory(zone, camera, detected_at=at(8), direction="IN")
    for direction in order:
        for _ in range(5):
            detection_factory(zone, camera, detected_at=at(9), direction=direction)

    for by_zone, scope in ((True, zone.id), (False, AREA)):
        flows = load_flows(session, spans(at(10), at(10)), by_zone=by_zone)[scope]
        assert counts_at(flows, [at(8), at(10)]) == [0, 10]
        assert load_peaks(session, start=at(0), end=at(10), by_zone=by_zone) == {scope: (10, at(8))}


def _expected(events, cutoff: datetime, *, inclusive: bool = False) -> int:
    """The rule as written: S(t) - min S(u) for u from one day before t's hour."""
    def level(moment: datetime, include: bool = False) -> int:
        return sum(delta for stamp, delta in events if stamp < moment or include and stamp == moment)

    since = hour_start(cutoff) - WINDOW
    now = level(cutoff, inclusive)
    inside = [stamp for stamp, _ in events if since <= stamp < cutoff]
    return now - min([now, level(since), *(level(stamp, True) for stamp in inside)])


@pytest.mark.parametrize("seed", range(12))
def test_counts_and_peaks_match_the_rule(session, zone_factory, camera_factory, seed):
    rng = random.Random(seed)
    zones = [zone_factory() for _ in range(3)]
    inactive = zone_factory(is_active=False)
    camera = camera_factory(zones[0])
    rows = [
        (rng.choice([*zones, inactive]), at(0, days_ago=3) + timedelta(minutes=10 * rng.randrange(4 * 144)),
         rng.choice(("IN", "OUT")))
        for _ in range(rng.choice((5, 40, 150)))
    ]
    session.execute(insert(Detection), [
        {"kind": "people_flow", "detected_at": stamp, "zone_id": zone.id, "camera_id": camera.id, "direction": direction}
        for zone, stamp, direction in rows
    ])
    start, end = at(0, days_ago=1), at(rng.randrange(1, 23), 35)
    edges = [start + n * HOUR for n in range(48) if start + n * HOUR < end] + [end]
    active = [(zone.id, stamp, 1 if direction == "IN" else -1) for zone, stamp, direction in rows if zone is not inactive]

    totals, sums = [], [0] * len(edges)
    for by_zone, scopes in ((False, [AREA]), (True, [zone.id for zone in zones])):
        flows = load_flows(session, spans(start, end), by_zone=by_zone)
        peaks = load_peaks(session, start=start, end=end, by_zone=by_zone)
        for scope in scopes:
            events = [(stamp, delta) for zone, stamp, delta in active if not by_zone or zone == scope]
            counts = counts_at(flows.get(scope, []), edges)
            assert counts == [_expected(events, edge) for edge in edges]
            if by_zone:
                sums = [total + count for total, count in zip(sums, counts, strict=True)]
            else:
                totals = counts
            moments = sorted({stamp for stamp, _ in events if start <= stamp < end})
            after = [(_expected(events, moment, inclusive=True), moment) for moment in moments]
            best = max(after, key=lambda item: item[0], default=None)
            opening = _expected(events, start)
            if best is None or opening > best[0]:
                best = (opening, start) if opening else None
            assert peaks.get(scope) == best
    assert all(0 <= total <= summed for total, summed in zip(totals, sums, strict=True))


def test_load_bucket_flows_excludes_between_ranges_and_cutoff(
    session, zone_factory, camera_factory, detection_factory
):
    first = datetime(2026, 6, 1, tzinfo=ZoneInfo("Asia/Jakarta"))
    day = timedelta(days=1)
    step = timedelta(hours=2)
    last = first + 2 * day
    end = last + timedelta(minutes=90)
    ranges = [(first, first + day), (last, last + day)]
    zone = zone_factory()
    other = zone_factory()
    inactive = zone_factory(is_active=False)
    camera = camera_factory(other)  # Historical detections keep their own zone.

    detection_factory(zone, camera, detected_at=first + step)
    detection_factory(other, camera, detected_at=first + step)
    detection_factory(inactive, camera, detected_at=first + step)
    detection_factory(zone, camera, detected_at=first + day)
    detection_factory(zone, camera, detected_at=last + timedelta(minutes=75), direction="OUT")
    detection_factory(zone, camera, detected_at=end)
    detection_factory(
        zone,
        camera,
        detected_at=first + 2 * step,
        kind="safe_zone_violation",
        direction=None,
        violation_type="restricted_zone",
    )
    session.execute(text("SET LOCAL TIME ZONE 'Asia/Jakarta'"))

    flows = load_bucket_flows(
        session, day_ranges=ranges, end=end, step=step, zone_id=zone.id
    )
    assert flows == {
        datetime(2026, 5, 31, 19, tzinfo=UTC): {zone.id: (1, 0)},
        datetime(2026, 6, 2, 17, tzinfo=UTC): {zone.id: (0, 1)},
    }
    assert all(bucket.tzinfo is UTC for bucket in flows)

    assert load_bucket_flows(session, day_ranges=ranges, end=end, step=None) == {
        datetime(2026, 5, 31, 17, tzinfo=UTC): {zone.id: (1, 0), other.id: (1, 0)},
        datetime(2026, 6, 2, 17, tzinfo=UTC): {zone.id: (0, 1)},
    }

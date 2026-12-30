from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from itertools import accumulate, chain, islice, pairwise
from operator import itemgetter
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import AppError
from app.core.time import iso_rfc3339, now_utc, to_wib, wib_day, wib_day_bounds
from app.models import Zone
from app.services import master, occupancy
from app.services.occupancy import (
    CRITICAL_PCT,
    occupancy_status,
    status_label,
    utilization_pct,
)
from app.services.people_flow import (
    AREA,
    HOUR,
    PROBED_DAYS,
    WINDOW,
    Flow,
    Span,
    counts_and_highs,
    load_flows,
    recording_since,
    spans,
)

_WEEKLY_OFFSETS = (7, 14, 21, 28)
_DAILY_OFFSETS = range(1, 8)
_QUARTER = timedelta(minutes=15)
_PER_HOUR = HOUR // _QUARTER


@dataclass(frozen=True)
class ForecastDay:
    """``line[i]`` is the count at the end of the hour that starts at ``buckets[i]``."""

    buckets: tuple[datetime, ...]
    line: tuple[int, ...] | None  # whole scope, netted across its zones
    peak: tuple[int, datetime] | None  # the scope's highest quarter, and its start
    zone_peaks: dict[int, tuple[int, datetime]]


def _lookback_days(day: date, offsets: Iterable[int]) -> Iterator[date]:
    for offset in offsets:
        yield day - timedelta(days=offset)


def _quarters(start: datetime, end: datetime) -> Iterator[datetime]:
    """Stride in UTC from the WIB day's start, keeping a partial final quarter."""
    while start < end:
        yield start
        start += _QUARTER


def _wib_slot(bucket: datetime) -> tuple[int, int, int, int]:
    local = to_wib(bucket)
    return local.hour, local.minute, local.second, local.fold


def _sample_days(day: date, usable: Collection[date]) -> list[date]:
    """Four matching weekdays, or the usable days among the last seven."""
    weekly = [d for d in _lookback_days(day, _WEEKLY_OFFSETS) if d in usable]
    if len(weekly) == len(_WEEKLY_OFFSETS):
        return weekly
    return [d for d in _lookback_days(day, _DAILY_OFFSETS) if d in usable]


def _means(samples: Collection[tuple[int, ...]]) -> list[Fraction]:
    return [Fraction(sum(values), len(samples)) for values in zip(*samples, strict=True)]


def _highest(counts: Iterable[int], quarters: tuple[datetime, ...]) -> tuple[int, datetime]:
    return max(zip(counts, quarters, strict=True), key=itemgetter(0))  # the earliest of a tie


class _History(NamedTuple):
    """Each sample day by quarter; a day without flow counts too."""

    counts: list[tuple[int, ...]]  # people inside at the quarter's end
    highs: list[tuple[int, ...]]  # most people inside during the quarter
    nets: list[tuple[int, ...]]  # IN - OUT from that day's midnight to the quarter's end


def _history(flows: list[Flow], days: list[tuple[datetime, ...]]) -> _History:
    """Each of the ascending ``days`` holds its quarter starts, then its end."""
    readings = iter(counts_and_highs(flows, chain.from_iterable(days)))
    net_flow = {flow.start: flow.ins - flow.outs for flow in flows}
    history = _History([], [], [])
    for *quarters, _ in days:
        next(readings)  # midnight: its count opens the first quarter, its high is another day's
        counts, highs = zip(*islice(readings, len(quarters)), strict=True)
        history.counts.append(counts)
        history.highs.append(highs)
        history.nets.append(tuple(accumulate(net_flow.get(start, 0) for start in quarters)))
    return history


def _ranges(days: Iterable[date]) -> list[Span]:
    runs: list[tuple[datetime, datetime]] = []  # neighbouring days, read as one range
    for start, end in map(wib_day_bounds, sorted(days)):
        if runs and start - runs[-1][1] <= WINDOW:
            runs[-1] = (runs[-1][0], end)
        else:
            runs.append((start, end))
    return [span for run in runs for span in spans(*run)]


def load_forecast(session: Session, *, day: date, zone_id: int | None = None) -> ForecastDay:
    quarters = tuple(_quarters(*wib_day_bounds(day)))
    buckets = quarters[::_PER_HOUR]
    target_slots = tuple(map(_wib_slot, quarters))
    aligned: dict[date, tuple[datetime, ...]] = {}  # quarter starts, then the day's end
    for sample_day in {*_lookback_days(day, _WEEKLY_OFFSETS), *_lookback_days(day, _DAILY_OFFSETS)}:
        start, end = wib_day_bounds(sample_day)
        sample = tuple(_quarters(start, end))
        if tuple(map(_wib_slot, sample)) == target_slots:
            aligned[sample_day] = (*sample, end)

    since = recording_since(session, day, zone_id=zone_id)
    samples: dict[int, list[date]] = {}
    for zone, start_day in since.items():
        if days := _sample_days(day, [d for d in aligned if d >= start_day]):
            samples[zone] = sorted(days)
    if not samples:
        return ForecastDay(buckets, None, None, {})

    flows = load_flows(
        session, _ranges(set().union(*samples.values())), by_zone=True, step=_QUARTER, zone_id=zone_id,
    )
    zones = {
        zone: _history(flows.get(zone, []), [aligned[d] for d in days])
        for zone, days in samples.items()
    }

    # Start from the area's own mean on the newest zone's sample days, when all zones were
    # recording. Then swap its net flow for the sum of the zones' means, each over its own
    # sample days, so a new camera counts in full.
    # Zones that never recorded before the target day have no crossings in that range.
    shared = samples[max(samples, key=since.__getitem__)]
    area_flows = load_flows(session, _ranges(shared), by_zone=False, step=_QUARTER, zone_id=zone_id)
    area = _history(area_flows.get(AREA, []), [aligned[d] for d in shared])
    extra = [
        sum(nets) - own
        for own, *nets in zip(
            _means(area.nets), *(_means(history.nets) for history in zones.values()), strict=True
        )
    ]
    totals = [max(round(mean + more), 0) for mean, more in zip(_means(area.counts), extra, strict=True)]
    zone_highs = {zone: _means(history.highs) for zone, history in zones.items()}
    # Zones with other sample days could count a crowd twice: a high can come before or after
    # people leave within its quarter, so take the smaller swap of the quarter's two ends, and
    # the area never holds more than its zones together.
    highs = [
        max(total, round(min(mean + min(swaps), cap)))
        for total, mean, swaps, cap in zip(
            totals, _means(area.highs), pairwise([0, *extra]),
            map(sum, zip(*zone_highs.values(), strict=True)), strict=True,
        )
    ]
    return ForecastDay(
        buckets,
        tuple(totals[i : i + _PER_HOUR][-1] for i in range(0, len(totals), _PER_HOUR)),
        _highest(highs, quarters),
        {zone: _highest(map(round, means), quarters) for zone, means in zone_highs.items()},
    )


def _invalid_day(message: str) -> AppError:
    return AppError(400, "VALIDATION_ERROR", message, [{"field": "date", "message": message}])


def _target_day(day: date | None, now: datetime) -> tuple[date, tuple[datetime, datetime]]:
    today = wib_day(now)
    day = day or today
    if day > today:
        raise _invalid_day("Tanggal tidak boleh setelah hari ini")
    try:
        wib_day_bounds(day - timedelta(days=PROBED_DAYS))
        return day, wib_day_bounds(day)
    except OverflowError as exc:
        raise _invalid_day("Tanggal di luar rentang prediksi") from exc


def _zone_scope(session: Session, zone_id: int | None = None) -> dict[int, Zone]:
    active = master.list_zones(session) if zone_id is None else [master.ensure_zone(session, zone_id)]
    return {zone.id: zone for zone in active if zone.id is not None}


def _peak(count: int, at: datetime) -> dict:
    return {"count": count, "at": iso_rfc3339(to_wib(at))}


def summary(
    session: Session,
    *,
    day: date | None = None,
    zone_id: int | None = None,
    as_of: datetime | None = None,
) -> dict:
    now = as_of or now_utc()
    day, _ = _target_day(day, now)
    scope = _zone_scope(session, zone_id)
    capacity = sum(zone.capacity for zone in scope.values())
    forecast = load_forecast(session, day=day, zone_id=zone_id)
    peak = _peak(*forecast.peak) if forecast.peak is not None else None
    if peak is not None:
        peak["utilization_pct"] = utilization_pct(peak["count"], capacity)

    critical = []
    for zone_pk, zone in scope.items():
        zone_peak = forecast.zone_peaks.get(zone_pk)
        if zone_peak is not None:
            utilization = utilization_pct(zone_peak[0], zone.capacity)
            if utilization >= CRITICAL_PCT:
                critical.append({
                    "id": zone_pk, "name": zone.name, "predicted_utilization_pct": utilization,
                })
    return {
        "date": day.isoformat(),
        "capacity": capacity,
        "predicted_peak": peak,
        "zones_over_threshold": {
            "threshold_pct": CRITICAL_PCT,
            "count": len(critical),
            "total_zones": len(scope),
            "forecasted_zones": len(forecast.zone_peaks),
            "zones": critical,
        },
        "model_version": "v1.0",
        "generated_at": iso_rfc3339(to_wib(now)),
    }


def timeseries(
    session: Session,
    *,
    day: date | None = None,
    zone_id: int | None = None,
    as_of: datetime | None = None,
) -> dict:
    now = as_of or now_utc()
    day, (_, end) = _target_day(day, now)
    scope = _zone_scope(session, zone_id)
    forecast = load_forecast(session, day=day, zone_id=zone_id)
    actuals = [
        point["occupancy"]
        for point in occupancy.timeseries(
            session, period="custom", start_date=day, end_date=day, zone_id=zone_id,
            granularity="hour", as_of=now,
        )["series"]
    ]

    band = settings.predictions_band_pct
    series = []
    for index, bucket in enumerate(forecast.buckets):
        predicted = forecast.line[index] if forecast.line is not None else None
        series.append({
            "bucket_start": iso_rfc3339(to_wib(bucket)),
            "actual": actuals[index] if index < len(actuals) else None,
            "predicted": predicted,
            "lower": round(Fraction(predicted * (100 - band), 100)) if predicted is not None else None,
            "upper": round(Fraction(predicted * (100 + band), 100)) if predicted is not None else None,
        })
    return {
        "capacity": sum(zone.capacity for zone in scope.values()),
        "now": {"at": iso_rfc3339(to_wib(now), timespec="auto"), "actual": actuals[-1]} if now < end else None,
        "band_pct": band,
        "series": series,
    }


def zones(
    session: Session,
    *,
    day: date | None = None,
    as_of: datetime | None = None,
) -> list[dict]:
    now = as_of or now_utc()
    day, (_, end) = _target_day(day, now)
    scope = _zone_scope(session)
    forecast = load_forecast(session, day=day)

    counts = occupancy.current_counts(session, as_of=min(now, end))

    rows = []
    for zone_pk, zone in scope.items():
        zone_peak = forecast.zone_peaks.get(zone_pk)
        peak = _peak(*zone_peak) if zone_peak is not None else None
        utilization = utilization_pct(peak["count"], zone.capacity) if peak is not None else None
        status = occupancy_status(utilization) if utilization is not None else None
        rows.append({
            "zone": {"id": zone_pk, "name": zone.name, "type": zone.type},
            "capacity": zone.capacity,
            "current_count": counts.get(zone_pk, 0),
            "predicted_peak": peak,
            "predicted_utilization_pct": utilization,
            "status": status,
            "status_label": status_label(status) if status is not None else None,
        })
    return rows

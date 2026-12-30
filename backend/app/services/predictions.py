from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from itertools import accumulate, chain, islice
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
    WINDOW,
    Flow,
    Span,
    counts_at,
    first_crossings,
    load_flows,
    spans,
)

_WEEKLY_OFFSETS = (7, 14, 21, 28)
_DAILY_OFFSETS = range(1, 8)


@dataclass(frozen=True)
class ForecastDay:
    buckets: tuple[datetime, ...]
    by_zone: dict[int, tuple[int, ...]]
    total: tuple[int, ...] | None  # whole scope, netted across its zones


def _lookback_days(day: date, offsets: Iterable[int]) -> Iterator[date]:
    for offset in offsets:
        yield day - timedelta(days=offset)


def _hourly_buckets(start: datetime, end: datetime) -> Iterator[datetime]:
    """Stride in UTC from the WIB day's start, keeping a partial final bucket."""
    while start < end:
        yield start
        start += HOUR


def _wib_slot(bucket: datetime) -> tuple[int, int, int, int]:
    local = to_wib(bucket)
    return local.hour, local.minute, local.second, local.fold


def _sample_days(day: date, usable: Collection[date]) -> list[date]:
    """Four matching weekdays, or the usable days among the last seven."""
    weekly = [d for d in _lookback_days(day, _WEEKLY_OFFSETS) if d in usable]
    if len(weekly) == len(_WEEKLY_OFFSETS):
        return weekly
    return [d for d in _lookback_days(day, _DAILY_OFFSETS) if d in usable]


def forecast_profile(
    day: date, history: Mapping[date, tuple[int, ...]]
) -> tuple[int, ...] | None:
    """Average complete, target-aligned snapshots for one zone."""
    samples = [history[d] for d in _sample_days(day, history)]
    if not samples:
        return None
    return tuple(map(round, _means(samples)))


def _means(samples: Collection[tuple[int, ...]]) -> list[Fraction]:
    return [Fraction(sum(values), len(samples)) for values in zip(*samples, strict=True)]


class _History(NamedTuple):
    """End-of-hour snapshots of the sample days; a day without flow counts too."""

    counts: dict[date, tuple[int, ...]]  # people inside
    nets: dict[date, tuple[int, ...]]  # IN - OUT since that day's midnight


def _history(flows: list[Flow], samples: Mapping[date, tuple[datetime, ...]]) -> _History:
    ends = ((*sample[1:], wib_day_bounds(day)[1]) for day, sample in samples.items())
    counts = iter(counts_at(flows, chain.from_iterable(ends)))
    net_flow = {flow.start: flow.ins - flow.outs for flow in flows}
    return _History(
        {day: tuple(islice(counts, len(sample))) for day, sample in samples.items()},
        {
            day: tuple(accumulate(net_flow.get(bucket, 0) for bucket in sample))
            for day, sample in samples.items()
        },
    )


def _ranges(days: Iterable[date]) -> list[Span]:
    runs: list[tuple[datetime, datetime]] = []  # neighbouring days, read as one range
    for start, end in map(wib_day_bounds, sorted(days)):
        if runs and start - runs[-1][1] <= WINDOW:
            runs[-1] = (runs[-1][0], end)
        else:
            runs.append((start, end))
    return [span for run in runs for span in spans(*run)]


def load_forecast(session: Session, *, day: date, zone_id: int | None = None) -> ForecastDay:
    buckets = tuple(_hourly_buckets(*wib_day_bounds(day)))
    target_slots = tuple(map(_wib_slot, buckets))
    usable: dict[date, tuple[datetime, ...]] = {}
    for sample_day in sorted({
        *_lookback_days(day, _WEEKLY_OFFSETS), *_lookback_days(day, _DAILY_OFFSETS),
    }):
        sample = tuple(_hourly_buckets(*wib_day_bounds(sample_day)))
        if tuple(map(_wib_slot, sample)) == target_slots:
            usable[sample_day] = sample

    first = first_crossings(session, zone_id=zone_id)
    samples: dict[int, dict[date, tuple[datetime, ...]]] = {}
    for zone, at in first.items():
        days = _sample_days(day, [d for d in usable if d >= wib_day(at)])
        samples[zone] = {d: usable[d] for d in sorted(days)}

    flows = load_flows(session, _ranges(set().union(*samples.values())), by_zone=True, zone_id=zone_id)
    zones = {zone: _history(flows.get(zone, []), days) for zone, days in samples.items()}
    by_zone = {
        zone: profile
        for zone, history in zones.items()
        if (profile := forecast_profile(day, history.counts)) is not None
    }
    if not by_zone:
        return ForecastDay(buckets, by_zone, None)

    # Zones average the net flow of their own sample days, so a new camera counts in
    # full. People already inside at midnight belong to these zones as a whole; average
    # them only over the newest zone's sample days, when all of the zones were recording.
    # Zones without a forecast have no crossings in that range.
    shared = samples[max(by_zone, key=first.__getitem__)]
    area_flows = load_flows(session, _ranges(shared), by_zone=False, zone_id=zone_id)
    area = _history(area_flows.get(AREA, []), shared)
    already_inside = [
        tuple(count - net for count, net in zip(area.counts[d], area.nets[d], strict=True))
        for d in shared
    ]
    parts = [*(zones[zone].nets.values() for zone in by_zone), already_inside]
    total = tuple(max(round(sum(values)), 0) for values in zip(*map(_means, parts), strict=True))
    return ForecastDay(buckets, by_zone, total)


def _invalid_day(message: str) -> AppError:
    return AppError(400, "VALIDATION_ERROR", message, [{"field": "date", "message": message}])


def _target_day(day: date | None, now: datetime) -> tuple[date, tuple[datetime, datetime]]:
    today = wib_day(now)
    day = day or today
    if day > today:
        raise _invalid_day("Tanggal tidak boleh setelah hari ini")
    try:
        wib_day_bounds(day - timedelta(days=_WEEKLY_OFFSETS[-1]))
        return day, wib_day_bounds(day)
    except OverflowError as exc:
        raise _invalid_day("Tanggal di luar rentang prediksi") from exc


def _zone_scope(session: Session, zone_id: int | None = None) -> dict[int, Zone]:
    active = master.list_zones(session) if zone_id is None else [master.ensure_zone(session, zone_id)]
    return {zone.id: zone for zone in active if zone.id is not None}


def _peak(buckets: tuple[datetime, ...], profile: tuple[int, ...]) -> dict:
    index = max(range(len(profile)), key=profile.__getitem__)
    return {"count": profile[index], "at": iso_rfc3339(to_wib(buckets[index]))}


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
    forecast = (
        load_forecast(session, day=day, zone_id=zone_id) if scope else ForecastDay((), {}, None)
    )
    total = forecast.total
    peak = _peak(forecast.buckets, total) if total is not None else None
    if peak is not None:
        peak["utilization_pct"] = utilization_pct(peak["count"], capacity)

    critical = []
    for zone_pk, zone in scope.items():
        profile = forecast.by_zone.get(zone_pk)
        if profile is not None:
            utilization = utilization_pct(max(profile), zone.capacity)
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
            "forecasted_zones": len(forecast.by_zone),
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
    day, (start, end) = _target_day(day, now)
    scope = _zone_scope(session, zone_id)
    forecast = (
        load_forecast(session, day=day, zone_id=zone_id)
        if scope
        else ForecastDay(tuple(_hourly_buckets(start, end)), {}, None)
    )
    total = forecast.total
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
        predicted = total[index] if total is not None else None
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
    if not scope:
        return []
    forecast = load_forecast(session, day=day)

    counts = occupancy.current_counts(session, as_of=min(now, end))

    rows = []
    for zone_pk, zone in scope.items():
        profile = forecast.by_zone.get(zone_pk)
        peak = _peak(forecast.buckets, profile) if profile is not None else None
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

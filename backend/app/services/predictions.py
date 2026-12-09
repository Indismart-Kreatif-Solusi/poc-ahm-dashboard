from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction

from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import AppError
from app.core.time import iso_rfc3339, now_utc, to_wib, wib_day, wib_day_bounds
from app.models import Zone
from app.services import master
from app.services.occupancy import (
    CRITICAL_PCT,
    occupancy_status,
    status_label,
    utilization_pct,
)
from app.services.people_flow import load_bucket_flows

_HOUR = timedelta(hours=1)
_WEEKLY_OFFSETS = (7, 14, 21, 28)
_DAILY_OFFSETS = range(1, 8)


@dataclass(frozen=True)
class ForecastDay:
    buckets: tuple[datetime, ...]
    by_zone: dict[int, tuple[int, ...]]


def _lookback_days(day: date, offsets: Iterable[int]) -> Iterator[date]:
    for offset in offsets:
        yield day - timedelta(days=offset)


def _hourly_buckets(start: datetime, end: datetime) -> Iterator[datetime]:
    """Stride in UTC from the WIB day's start, keeping a partial final bucket."""
    while start < end:
        yield start
        start += _HOUR


def _wib_slot(bucket: datetime) -> tuple[int, int, int, int]:
    local = to_wib(bucket)
    return local.hour, local.minute, local.second, local.fold


def _apply_flows(net: dict[int, int], counts: Mapping[int, tuple[int, int]]) -> None:
    """Keep raw balances; clamp only when reading an occupancy snapshot."""
    for zone, (ins, outs) in counts.items():
        net[zone] = net.get(zone, 0) + ins - outs


def forecast_profile(
    day: date, history: Mapping[date, tuple[int, ...]]
) -> tuple[int, ...] | None:
    """Average complete, target-aligned snapshots for one zone."""
    samples = [history[d] for d in _lookback_days(day, _WEEKLY_OFFSETS) if d in history]
    if len(samples) != len(_WEEKLY_OFFSETS):
        samples = [history[d] for d in _lookback_days(day, _DAILY_OFFSETS) if d in history]
    if not samples:
        return None
    return tuple(round(Fraction(sum(values), len(samples))) for values in zip(*samples, strict=True))


def load_forecast(session: Session, *, day: date, zone_id: int | None = None) -> ForecastDay:
    start, end = wib_day_bounds(day)
    buckets = tuple(_hourly_buckets(start, end))
    target_slots = tuple(map(_wib_slot, buckets))
    sample_days = sorted({
        *_lookback_days(day, _WEEKLY_OFFSETS),
        *_lookback_days(day, _DAILY_OFFSETS),
    })
    ranges = [wib_day_bounds(sample_day) for sample_day in sample_days]
    flows = load_bucket_flows(session, day_ranges=ranges, end=start, step=_HOUR, zone_id=zone_id)

    histories: defaultdict[int, dict[date, tuple[int, ...]]] = defaultdict(dict)
    for sample_day, (sample_start, sample_end) in zip(sample_days, ranges, strict=True):
        sample_buckets = tuple(_hourly_buckets(sample_start, sample_end))
        if len(sample_buckets) != len(buckets) or any(
            _wib_slot(bucket) != slot
            for bucket, slot in zip(sample_buckets, target_slots, strict=True)
        ):
            continue

        net: dict[int, int] = {}
        profiles: dict[int, list[int]] = {}
        for index, bucket in enumerate(sample_buckets):
            for zone, balance in net.items():
                profiles[zone][index] = max(0, balance)
            if counts := flows.get(bucket):
                for zone in counts:
                    if zone not in net:
                        profiles[zone] = [0] * len(buckets)
                _apply_flows(net, counts)
        for zone, snapshots in profiles.items():
            histories[zone][sample_day] = tuple(snapshots)

    by_zone = {
        zone: profile
        for zone, history in histories.items()
        if (profile := forecast_profile(day, history)) is not None
    }
    return ForecastDay(buckets, by_zone)


def total_profile(forecast: ForecastDay, zone_ids: Collection[int]) -> tuple[int, ...] | None:
    """Sum simultaneous snapshots only for complete, non-empty coverage."""
    profiles = []
    for zone in zone_ids:
        profile = forecast.by_zone.get(zone)
        if profile is None:
            return None
        profiles.append(profile)
    return tuple(map(sum, zip(*profiles, strict=True))) if profiles else None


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
    forecast = load_forecast(session, day=day, zone_id=zone_id) if scope else ForecastDay((), {})
    total = total_profile(forecast, scope)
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
    cutoff = min(now, end)
    scope = _zone_scope(session, zone_id)
    forecast = (
        load_forecast(session, day=day, zone_id=zone_id)
        if scope
        else ForecastDay(tuple(_hourly_buckets(start, end)), {})
    )
    total = total_profile(forecast, scope)
    flows = (
        load_bucket_flows(
            session, day_ranges=[(start, end)], end=cutoff, step=_HOUR, zone_id=zone_id,
        )
        if scope and cutoff > start
        else {}
    )

    band = settings.predictions_band_pct
    net: dict[int, int] = {}
    actual = 0
    series = []
    for index, bucket in enumerate(forecast.buckets):
        predicted = total[index] if total is not None else None
        series.append({
            "bucket_start": iso_rfc3339(to_wib(bucket)),
            "actual": actual if bucket <= cutoff else None,
            "predicted": predicted,
            "lower": round(Fraction(predicted * (100 - band), 100)) if predicted is not None else None,
            "upper": round(Fraction(predicted * (100 + band), 100)) if predicted is not None else None,
        })
        # Render the start-of-hour snapshot before applying that hour's events.
        if counts := flows.get(bucket):
            _apply_flows(net, counts)
            actual = sum(max(0, balance) for balance in net.values())
    return {
        "capacity": sum(zone.capacity for zone in scope.values()),
        "now": {"at": iso_rfc3339(to_wib(now), timespec="auto"), "actual": actual} if now < end else None,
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
    day, (start, end) = _target_day(day, now)
    scope = _zone_scope(session)
    if not scope:
        return []
    forecast = load_forecast(session, day=day)

    cutoff = min(now, end)
    counts = (
        load_bucket_flows(session, day_ranges=[(start, end)], end=cutoff, step=None).get(start, {})
        if cutoff > start
        else {}
    )

    rows = []
    for zone_pk, zone in scope.items():
        ins, outs = counts.get(zone_pk, (0, 0))
        profile = forecast.by_zone.get(zone_pk)
        peak = _peak(forecast.buckets, profile) if profile is not None else None
        utilization = utilization_pct(peak["count"], zone.capacity) if peak is not None else None
        status = occupancy_status(utilization) if utilization is not None else None
        rows.append({
            "zone": {"id": zone_pk, "name": zone.name, "type": zone.type},
            "capacity": zone.capacity,
            "current_count": max(0, ins - outs),
            "predicted_peak": peak,
            "predicted_utilization_pct": utilization,
            "status": status,
            "status_label": status_label(status) if status is not None else None,
        })
    return rows

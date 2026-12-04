from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, assert_never

from app.core.errors import AppError
from app.core.time import wib_day, wib_day_bounds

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
Granularity = Literal["15m", "hour", "day"]

_GRANULARITIES = ("15m", "hour", "day")


@dataclass(frozen=True)
class Period:
    name: PeriodName
    start: datetime  # UTC, aware
    end: datetime  # UTC, aware, exclusive
    granularity: Granularity
    previous_start: datetime | None
    previous_end: datetime | None


def _bad_request(message: str, field: str) -> AppError:
    return AppError(
        400, "VALIDATION_ERROR", message, [{"field": field, "message": message}]
    )


def _month_start(day: date) -> date:
    return day.replace(day=1)


def period_bounds(
    period: PeriodName,
    start_date: date | None,
    end_date: date | None,
    *,
    as_of: datetime,
    clamp_end_to_as_of: bool,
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
        try:
            end = wib_day_bounds(end_date)[1]
        except OverflowError:
            raise _bad_request(
                "end_date di luar rentang kalender", "end_date"
            ) from None
        if clamp_end_to_as_of:
            if start > as_of:
                raise _bad_request("start_date tidak boleh di masa depan", "start_date")
            end = min(end, as_of)
        return start, end

    # Clamp open periods for requests that need a wall-clock cutoff.
    today = wib_day(as_of)
    end_of_today = wib_day_bounds(today)[1]
    if period in ("live", "today"):
        start, end = wib_day_bounds(today)
    elif period == "yesterday":
        start, end = wib_day_bounds(today - timedelta(days=1))
    elif period == "last_7_days":
        start, end = wib_day_bounds(today - timedelta(days=6))[0], end_of_today
    elif period == "last_30_days":
        start, end = wib_day_bounds(today - timedelta(days=29))[0], end_of_today
    elif period == "this_month":
        start, end = wib_day_bounds(_month_start(today))[0], end_of_today
    elif period == "last_month":
        first_this_month = _month_start(today)
        first_last_month = _month_start(first_this_month - timedelta(days=1))
        start = wib_day_bounds(first_last_month)[0]
        end = wib_day_bounds(first_this_month)[0]
    else:
        assert_never(period)
    if clamp_end_to_as_of:
        end = min(end, as_of)
    return start, end


def previous_bounds(
    period: PeriodName,
    *,
    start: datetime,
    end: datetime,
) -> tuple[datetime, datetime] | None:
    if period == "live":
        return None
    if period in ("today", "yesterday"):
        return start - timedelta(days=1), end - timedelta(days=1)
    if period in ("last_7_days", "last_30_days"):
        shift = timedelta(days=7 if period == "last_7_days" else 30)
        return start - shift, end - shift
    if period == "this_month":
        first_this_month = _month_start(wib_day(start))
        first_last_month = _month_start(first_this_month - timedelta(days=1))
        previous_start = wib_day_bounds(first_last_month)[0]
        previous_end = previous_start + (end - start)
        if previous_end > wib_day_bounds(first_this_month)[0]:
            return None
        return previous_start, previous_end
    if period == "last_month":
        first_this_month = wib_day(start)
        first_last_month = _month_start(first_this_month - timedelta(days=1))
        return wib_day_bounds(first_last_month)[0], start
    if period == "custom":
        try:
            return start - (end - start), start
        except OverflowError:
            return None
    assert_never(period)


def default_granularity(
    period: PeriodName,
    start_date: date | None,
    end_date: date | None,
) -> Granularity:
    if period == "live":
        return "15m"
    if period in ("today", "yesterday"):
        return "hour"
    if period == "custom":
        if start_date is None or end_date is None:
            raise _bad_request(
                "start_date dan end_date wajib untuk period=custom", "period"
            )
        return "hour" if (end_date - start_date).days < 2 else "day"
    return "day"


def resolve_period(
    period: PeriodName,
    start_date: date | None,
    end_date: date | None,
    granularity: Granularity | None,
    *,
    as_of: datetime,
    clamp_end_to_as_of: bool,
) -> Period:
    start, end = period_bounds(
        period,
        start_date,
        end_date,
        as_of=as_of,
        clamp_end_to_as_of=clamp_end_to_as_of,
    )
    if granularity is None:
        granularity = default_granularity(period, start_date, end_date)
    elif granularity not in _GRANULARITIES:
        raise _bad_request(
            "granularity harus salah satu dari 15m, hour, day", "granularity"
        )
    previous = previous_bounds(period, start=start, end=end)
    return Period(
        name=period,
        start=start,
        end=end,
        granularity=granularity,
        previous_start=previous[0] if previous else None,
        previous_end=previous[1] if previous else None,
    )
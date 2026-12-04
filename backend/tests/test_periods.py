from datetime import UTC, date, datetime, time
from typing import cast
from zoneinfo import ZoneInfo

import pytest

from app.core.errors import AppError
from app.services.periods import (
    Granularity,
    Period,
    default_granularity,
    period_bounds,
    previous_bounds,
    resolve_period,
)

WIB = ZoneInfo("Asia/Jakarta")
AS_OF = datetime(2026, 3, 15, 10, 35, tzinfo=UTC)  # 17:35 WIB


def wib(day: date, hour: int = 0, minute: int = 0) -> datetime:
    """Instant UTC untuk jam dinding WIB pada tanggal tertentu."""
    return datetime.combine(day, time(hour, minute), tzinfo=WIB).astimezone(UTC)


def _assert_error(exc_info, field: str) -> None:
    error = exc_info.value
    assert error.status_code == 400
    assert error.code == "VALIDATION_ERROR"
    assert error.details[0]["field"] == field


@pytest.mark.parametrize(
    ("period", "start_day"),
    [
        ("today", date(2026, 3, 15)),
        ("last_7_days", date(2026, 3, 9)),
        ("this_month", date(2026, 3, 1)),
    ],
)
def test_open_periods_clamp_to_as_of_or_end_of_wib_day(period, start_day):
    assert period_bounds(
        period, None, None, as_of=AS_OF, clamp_end_to_as_of=True
    ) == (wib(start_day), AS_OF)
    assert period_bounds(
        period, None, None, as_of=AS_OF, clamp_end_to_as_of=False
    ) == (wib(start_day), wib(date(2026, 3, 16)))


@pytest.mark.parametrize(
    ("period", "first_day", "last_day"),
    [
        ("yesterday", date(2026, 3, 14), date(2026, 3, 15)),
        ("last_month", date(2026, 2, 1), date(2026, 3, 1)),
    ],
)
def test_closed_periods_always_cover_full_wib_days(period, first_day, last_day):
    expected = (wib(first_day), wib(last_day))
    for clamp in (False, True):
        assert (
            period_bounds(
                period, None, None, as_of=AS_OF, clamp_end_to_as_of=clamp
            )
            == expected
        )


def test_custom_range_ending_in_future_clamps_only_when_requested():
    start_date, end_date = date(2026, 3, 10), date(2026, 3, 18)
    assert period_bounds(
        "custom",
        start_date,
        end_date,
        as_of=AS_OF,
        clamp_end_to_as_of=True,
    ) == (wib(start_date), AS_OF)
    assert period_bounds(
        "custom",
        start_date,
        end_date,
        as_of=AS_OF,
        clamp_end_to_as_of=False,
    ) == (wib(start_date), wib(date(2026, 3, 19)))


def test_custom_future_start_is_invalid_when_clamped_to_now():
    future = date(2026, 4, 1)
    with pytest.raises(AppError) as exc_info:
        period_bounds("custom", future, future, as_of=AS_OF, clamp_end_to_as_of=True)
    _assert_error(exc_info, "start_date")


def test_previous_today_is_same_clock_yesterday():
    start, end = period_bounds(
        "today", None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert previous_bounds("today", start=start, end=end) == (
        wib(date(2026, 3, 14)),
        wib(date(2026, 3, 14), 17, 35),
    )


def test_previous_yesterday_is_two_days_ago():
    start, end = period_bounds(
        "yesterday", None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert previous_bounds("yesterday", start=start, end=end) == (
        wib(date(2026, 3, 13)),
        wib(date(2026, 3, 14)),
    )


def test_previous_last_7_days():
    start, end = period_bounds(
        "last_7_days", None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert previous_bounds("last_7_days", start=start, end=end) == (
        wib(date(2026, 3, 2)),
        wib(date(2026, 3, 8), 17, 35),
    )


def test_previous_last_30_days():
    start, end = period_bounds(
        "last_30_days", None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert previous_bounds("last_30_days", start=start, end=end) == (
        wib(date(2026, 1, 15)),
        wib(date(2026, 2, 13), 17, 35),
    )


@pytest.mark.parametrize(
    ("current", "previous_end"),
    [
        (wib(date(2026, 3, 28), 17, 35), wib(date(2026, 2, 28), 17, 35)),
        (wib(date(2026, 3, 29)), wib(date(2026, 3, 1))),
        (wib(date(2026, 3, 29), 0, 1), None),
    ],
)
def test_previous_this_month_requires_the_same_elapsed_time(current, previous_end):
    resolved = resolve_period(
        "this_month", None, None, None, as_of=current, clamp_end_to_as_of=True
    )
    assert resolved.previous_start == (
        wib(date(2026, 2, 1)) if previous_end is not None else None
    )
    assert resolved.previous_end == previous_end


def test_previous_last_month_is_the_month_before_it():
    start, end = period_bounds(
        "last_month", None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert previous_bounds("last_month", start=start, end=end) == (
        wib(date(2026, 1, 1)),
        wib(date(2026, 2, 1)),
    )


def test_previous_custom_has_the_same_length():
    start, end = period_bounds(
        "custom",
        date(2026, 2, 10),
        date(2026, 2, 12),
        as_of=AS_OF,
        clamp_end_to_as_of=True,
    )
    assert previous_bounds("custom", start=start, end=end) == (
        wib(date(2026, 2, 7)),
        wib(date(2026, 2, 10)),
    )


def test_previous_live_and_custom_underflow_are_none():
    assert previous_bounds("live", start=wib(date(2026, 3, 15)), end=AS_OF) is None
    assert (
        previous_bounds(
            "custom",
            start=datetime(1, 1, 2, tzinfo=UTC),
            end=datetime(1, 1, 4, tzinfo=UTC),
        )
        is None
    )


@pytest.mark.parametrize(
    ("period", "start_date", "end_date", "expected"),
    [
        ("live", None, None, "15m"),
        ("today", None, None, "hour"),
        ("yesterday", None, None, "hour"),
        ("last_7_days", None, None, "day"),
        ("last_30_days", None, None, "day"),
        ("this_month", None, None, "day"),
        ("last_month", None, None, "day"),
        ("custom", date(2026, 2, 10), date(2026, 2, 11), "hour"),
        ("custom", date(2026, 2, 10), date(2026, 2, 12), "day"),
    ],
)
def test_default_granularity(period, start_date, end_date, expected):
    assert default_granularity(period, start_date, end_date) == expected


@pytest.mark.parametrize(
    ("start_date", "end_date", "field"),
    [
        (None, None, "period"),
        (None, date(2026, 1, 1), "period"),
        (date(2026, 1, 1), None, "period"),
        (date(2026, 1, 2), date(2026, 1, 1), "start_date"),
        (date(2026, 1, 1), date(2026, 4, 2), "end_date"),
        (date(9999, 12, 30), date.max, "end_date"),
        (date.min, date(1, 1, 2), "start_date"),
    ],
)
def test_custom_period_validation(start_date, end_date, field):
    with pytest.raises(AppError) as exc_info:
        period_bounds(
            "custom",
            start_date,
            end_date,
            as_of=AS_OF,
            clamp_end_to_as_of=False,
        )
    _assert_error(exc_info, field)


def test_resolve_period_defaults_granularity_and_previous():
    resolved = resolve_period(
        "today", None, None, None, as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert resolved == Period(
        name="today",
        start=wib(date(2026, 3, 15)),
        end=AS_OF,
        granularity="hour",
        previous_start=wib(date(2026, 3, 14)),
        previous_end=wib(date(2026, 3, 14), 17, 35),
    )


def test_resolve_period_keeps_explicit_granularity_and_live_has_no_previous():
    resolved = resolve_period(
        "live", None, None, "day", as_of=AS_OF, clamp_end_to_as_of=True
    )
    assert resolved.granularity == "day"
    assert resolved.previous_start is None
    assert resolved.previous_end is None


def test_resolve_period_rejects_unknown_granularity():
    with pytest.raises(AppError) as exc_info:
        resolve_period(
            "today",
            None,
            None,
            cast(Granularity, "week"),
            as_of=AS_OF,
            clamp_end_to_as_of=True,
        )
    _assert_error(exc_info, "granularity")
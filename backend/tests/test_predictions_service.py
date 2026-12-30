from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.services import predictions
from app.services.people_flow import AREA, Flow
from app.services.predictions import ForecastDay, forecast_profile

_TARGET = date(2026, 11, 16)


def _at_nine(count: int) -> tuple[int, ...]:
    return (0,) * 9 + (count,) + (0,) * 14


def test_four_matching_weekdays_take_precedence():
    history = {
        _TARGET - timedelta(weeks=weeks): _at_nine(count)
        for weeks, count in enumerate((10, 20, 20, 40), start=1)
    }
    history[_TARGET - timedelta(days=1)] = _at_nine(99)

    assert forecast_profile(_TARGET, history) == _at_nine(22)


def test_fallback_replaces_incomplete_weekday_sample():
    history = {
        _TARGET - timedelta(days=28): _at_nine(99),
        _TARGET - timedelta(days=21): _at_nine(99),
        _TARGET - timedelta(days=7): _at_nine(10),
        _TARGET - timedelta(days=1): _at_nine(30),
        _TARGET: _at_nine(99),
        _TARGET + timedelta(days=1): _at_nine(99),
    }

    assert forecast_profile(_TARGET, history) == _at_nine(20)


def test_no_matching_or_fallback_history_returns_none():
    history = {
        _TARGET - timedelta(days=14): _at_nine(10),
        _TARGET - timedelta(days=8): _at_nine(20),
        _TARGET: _at_nine(99),
        _TARGET + timedelta(days=1): _at_nine(99),
    }

    assert forecast_profile(_TARGET, history) is None


def test_sample_days_need_all_four_weekdays_or_use_the_last_week():
    for usable, expected in (
        ((28, 21, 14, 7, 1), [7, 14, 21, 28]),
        ((21, 14, 7, 3, 1), [1, 3, 7]),
        ((14, 8), []),
    ):
        days = {_TARGET - timedelta(days=offset) for offset in usable}
        assert predictions._sample_days(_TARGET, days) == [
            _TARGET - timedelta(days=offset) for offset in expected
        ]


def test_only_the_sample_days_and_the_day_before_each_are_read(monkeypatch: pytest.MonkeyPatch):
    midnight = datetime(2026, 11, 15, 17, tzinfo=UTC)  # 00:00 WIB on the target day

    def read(oldest: int, newest: int) -> tuple[datetime, datetime, datetime]:
        start = midnight - timedelta(days=oldest + 1)
        return start, start, midnight - timedelta(days=newest - 1)

    first = {1: midnight - timedelta(days=40)}
    reads = []
    monkeypatch.setattr(predictions, "first_crossings", lambda *_args, **_kwargs: first)
    monkeypatch.setattr(
        predictions, "load_flows",
        lambda _session, ranges, *, by_zone, **_kwargs: reads.append((by_zone, ranges)) or {},
    )
    weekly = [read(days, days) for days in (28, 21, 14, 7)]
    with Session() as session:
        assert predictions.load_forecast(session, day=_TARGET).by_zone == {1: (0,) * 24}
        assert reads == [(True, weekly), (False, weekly)]

        # A zone that is two days old adds those days; the area needs nothing else.
        first[2] = midnight - timedelta(days=2)
        reads.clear()
        predictions.load_forecast(session, day=_TARGET)
        assert reads == [(True, [*weekly, read(2, 1)]), (False, [read(2, 1)])]


def _load_forecast(
    monkeypatch: pytest.MonkeyPatch, day: date, flows: dict[datetime, dict[int, tuple[int, int]]]
) -> ForecastDay:
    # PostgreSQL aggregation is tested separately; these are its returned rows.
    def load_flows(*_args, by_zone: bool, **_kwargs) -> dict[int, list[Flow]]:
        rows: dict[int, list[Flow]] = {}
        levels: dict[int, int] = {}
        for start, counts in flows.items():
            for zone, (ins, outs) in counts.items():
                scope = zone if by_zone else AREA
                level = levels[scope] = levels.get(scope, 0) + ins - outs
                rows.setdefault(scope, []).append(Flow(start, ins, outs, level, level, 0))
        return rows

    first: dict[int, datetime] = {}
    for start, counts in flows.items():
        for zone in counts:
            first.setdefault(zone, start)
    monkeypatch.setattr(predictions, "load_flows", load_flows)
    monkeypatch.setattr(predictions, "first_crossings", lambda *_args, **_kwargs: first)
    with Session() as session:
        return predictions.load_forecast(session, day=day)


def test_forecast_counts_from_the_lowest_point_and_keeps_net_zero_days(
    monkeypatch: pytest.MonkeyPatch,
):
    forecast = _load_forecast(monkeypatch, _TARGET, {
        datetime(2026, 11, 14, 17, tzinfo=UTC): {1: (0, 3)},  # 00:00 WIB
        datetime(2026, 11, 14, 18, tzinfo=UTC): {1: (2, 0)},
        datetime(2026, 11, 14, 19, tzinfo=UTC): {1: (2, 0)},
        datetime(2026, 11, 15, 16, tzinfo=UTC): {2: (1, 1)},  # 23:00 WIB
    })

    assert forecast.by_zone == {1: (0, 2) + (4,) * 22, 2: (0,) * 24}


def test_forecast_aligns_wib_slots_across_offset_change(monkeypatch: pytest.MonkeyPatch):
    forecast = _load_forecast(monkeypatch, date(1948, 5, 4), {
        datetime(1948, 4, 29, 17, 30, tzinfo=UTC): {1: (7, 0)},  # Apr 30 01:00 (+07:30)
        datetime(1948, 4, 30, 17, 30, tzinfo=UTC): {1: (99, 0)},  # May 1 01:30 (+08:00)
        datetime(1948, 5, 2, 17, tzinfo=UTC): {1: (3, 0)},  # May 3 01:00 (+08:00)
    })

    assert forecast.buckets[:3] == (
        datetime(1948, 5, 3, 16, tzinfo=UTC),
        datetime(1948, 5, 3, 17, tzinfo=UTC),
        datetime(1948, 5, 3, 18, tzinfo=UTC),
    )
    # Apr 30, May 2 and May 3 count; May 1 starts at 00:30. Its 99 people are still inside
    # at 01:00 on May 2, then that quiet day is empty: (0 + 99 + 0) / 3, (7 + 0 + 3) / 3.
    assert forecast.by_zone == {1: (33,) + (3,) * 23}


def test_forecast_rejects_history_with_an_extra_wib_slot(monkeypatch: pytest.MonkeyPatch):
    forecast = _load_forecast(monkeypatch, date(1950, 5, 1), {
        # The final bucket starts at the repeated 23:30 WIB on Apr 30.
        datetime(1950, 4, 30, 16, tzinfo=UTC): {1: (1, 0)},
    })

    assert forecast.by_zone == {}

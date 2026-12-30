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

    monkeypatch.setattr(predictions, "load_flows", load_flows)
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

    assert forecast.by_zone == {1: (0, 0, 2) + (4,) * 21, 2: (0,) * 24}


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
    assert forecast.by_zone == {1: (0, 0) + (5,) * 22}


def test_forecast_rejects_history_with_an_extra_wib_slot(monkeypatch: pytest.MonkeyPatch):
    forecast = _load_forecast(monkeypatch, date(1950, 5, 1), {
        # The final bucket starts at the repeated 23:30 WIB on Apr 30.
        datetime(1950, 4, 30, 16, tzinfo=UTC): {1: (1, 0)},
    })

    assert forecast.by_zone == {}

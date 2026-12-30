from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.time import wib_day
from app.services import predictions
from app.services.people_flow import AREA, Flow
from app.services.predictions import ForecastDay

_TARGET = date(2026, 11, 16)


def test_sample_days_need_all_four_weekdays_or_use_the_last_week():
    for usable, expected in (
        ((28, 21, 14, 7, 1), [7, 14, 21, 28]),
        ((21, 14, 7, 3, 1), [1, 3, 7]),
        ((28, 21, 7, 1, 0, -1), [1, 7]),
        ((14, 8, 0, -1), []),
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

    since = {1: _TARGET - timedelta(days=40)}
    reads = []
    monkeypatch.setattr(predictions, "recording_since", lambda *_args, **_kwargs: since)
    monkeypatch.setattr(
        predictions, "load_flows",
        lambda _session, ranges, *, by_zone, **_kwargs: reads.append((by_zone, ranges)) or {},
    )
    weekly = [read(days, days) for days in (28, 21, 14, 7)]
    with Session() as session:
        assert predictions.load_forecast(session, day=_TARGET).line == (0,) * 24
        assert reads == [(True, weekly), (False, weekly)]

        # A zone that is two days old adds those days; the area needs nothing else.
        since[2] = _TARGET - timedelta(days=2)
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

    since: dict[int, date] = {}
    for start, counts in flows.items():
        for zone in counts:
            since.setdefault(zone, wib_day(start))
    monkeypatch.setattr(predictions, "load_flows", load_flows)
    monkeypatch.setattr(predictions, "recording_since", lambda *_args, **_kwargs: since)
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

    assert forecast.line == (0, 2) + (4,) * 22
    assert forecast.zone_peaks == {
        1: (4, datetime(2026, 11, 15, 19, tzinfo=UTC)),  # 02:00 WIB on the target day
        2: (0, datetime(2026, 11, 15, 17, tzinfo=UTC)),
    }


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
    assert forecast.line == (33,) + (3,) * 23


def test_forecast_rejects_history_with_an_extra_wib_slot(monkeypatch: pytest.MonkeyPatch):
    forecast = _load_forecast(monkeypatch, date(1950, 5, 1), {
        # The final bucket starts at the repeated 23:30 WIB on Apr 30.
        datetime(1950, 4, 30, 16, tzinfo=UTC): {1: (1, 0)},
    })

    assert (forecast.line, forecast.peak, forecast.zone_peaks) == (None, None, {})


def test_a_partial_final_hour_ends_at_midnight(monkeypatch: pytest.MonkeyPatch):
    # 1923-12-31 lasts 23 h 47 min 12 s: its last quarter is cut short at 16:40 UTC.
    forecast = _load_forecast(monkeypatch, date(1924, 1, 1), {
        datetime(1923, 12, 31, 16, 37, 48, tzinfo=UTC): {1: (5, 0)},  # 23:45 WIB
        datetime(1923, 12, 31, 16, 40, tzinfo=UTC): {1: (9, 0)},  # 00:00 WIB on Jan 1
    })

    assert forecast.line == (0,) * 23 + (5,)
    assert forecast.peak == (5, datetime(1924, 1, 1, 16, 25, tzinfo=UTC))  # 23:45 WIB

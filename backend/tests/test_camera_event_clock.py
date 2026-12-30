from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.errors import AppError
from app.services import camera_events

AS_OF = datetime(2026, 1, 1, 3, tzinfo=UTC)  # 10:00 WIB
NEXT_WIB_MIDNIGHT = datetime(2026, 1, 1, 17, tzinfo=UTC)  # 2026-01-02 00:00 WIB


def _counts(session, **overrides):
    params = {
        "period": "today",
        "start_date": None,
        "end_date": None,
        "zone_id": None,
    }
    params.update(overrides)
    return camera_events.camera_event_counts(session, **params)


def test_today_excludes_the_cutoff_and_future_rows(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=AS_OF - timedelta(microseconds=1))
    detection_factory(zone, camera, detected_at=AS_OF)
    detection_factory(zone, camera, detected_at=AS_OF + timedelta(seconds=30))

    assert _counts(session, as_of=AS_OF)[0]["event_count"] == 1


def test_wib_rollover_switches_days_at_midnight(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=AS_OF)
    detection_factory(zone, camera, detected_at=NEXT_WIB_MIDNIGHT)

    assert _counts(session, as_of=NEXT_WIB_MIDNIGHT - timedelta(microseconds=1))[0][
        "event_count"
    ] == 1
    assert _counts(session, as_of=NEXT_WIB_MIDNIGHT)[0]["event_count"] == 0
    assert _counts(session, as_of=NEXT_WIB_MIDNIGHT + timedelta(microseconds=1))[0][
        "event_count"
    ] == 1


def test_live_and_today_use_the_explicit_cutoff(
    session, zone_factory, camera_factory, detection_factory, monkeypatch
):
    monkeypatch.setattr(
        "app.services.camera_events.now_utc",
        lambda: AS_OF + timedelta(days=1),
    )
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    # 23:59:59.999999 WIB: the last instant of the as_of day.
    detection_factory(
        zone, camera, detected_at=datetime(2026, 1, 1, 16, 59, 59, 999999, tzinfo=UTC)
    )

    for period in ("live", "today"):
        assert _counts(session, period=period, as_of=AS_OF)[0]["event_count"] == 0
        assert (
            _counts(session, period=period, as_of=NEXT_WIB_MIDNIGHT)[0]["event_count"]
            == 0
        )


@pytest.mark.parametrize(
    ("start", "end", "want"),
    [
        (date(2025, 12, 31), date(2025, 12, 31), 1),
        (date(2025, 12, 31), date(2026, 1, 2), 2),
    ],
    ids=["past-day", "through-today"],
)
def test_custom_intersects_inclusive_wib_dates_with_exclusive_cutoff(
    session, zone_factory, camera_factory, detection_factory, start, end, want
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    for timestamp in (
        datetime(2025, 12, 31, 16, 59, 59, 999999, tzinfo=UTC),
        AS_OF - timedelta(microseconds=1),
        AS_OF,
        AS_OF + timedelta(hours=1),
        NEXT_WIB_MIDNIGHT,
    ):
        detection_factory(zone, camera, detected_at=timestamp)

    rows = _counts(session, period="custom", start_date=start, end_date=end, as_of=AS_OF)
    assert rows[0]["event_count"] == want


def test_custom_rejects_start_after_cutoff(session):
    with pytest.raises(AppError) as exc:
        _counts(
            session,
            period="custom",
            start_date=date(2026, 1, 2),
            end_date=date(2026, 1, 2),
            as_of=AS_OF,
        )

    assert exc.value.status_code == 400
    assert exc.value.code == "VALIDATION_ERROR"
    assert exc.value.details and exc.value.details[0]["field"] == "start_date"


def test_custom_starting_at_wib_midnight_cutoff_is_empty(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=NEXT_WIB_MIDNIGHT)

    rows = _counts(
        session,
        period="custom",
        start_date=date(2026, 1, 2),
        end_date=date(2026, 1, 2),
        as_of=NEXT_WIB_MIDNIGHT,
    )

    assert rows[0]["event_count"] == 0


def test_default_as_of_reads_the_clock_once(
    session, zone_factory, camera_factory, detection_factory, monkeypatch
):
    calls = []

    def fake_now():
        calls.append(1)
        return AS_OF

    monkeypatch.setattr(camera_events, "now_utc", fake_now)
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=AS_OF - timedelta(microseconds=1))

    assert _counts(session)[0]["event_count"] == 1
    assert len(calls) == 1

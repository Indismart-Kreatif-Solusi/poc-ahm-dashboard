from datetime import UTC, datetime, timedelta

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


def test_today_counts_the_full_wib_day_regardless_of_wall_clock(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=AS_OF)
    detection_factory(zone, camera, detected_at=AS_OF + timedelta(seconds=30))

    # Rows stamped at or ahead of the wall clock still count.
    assert _counts(session, as_of=AS_OF)[0]["event_count"] == 2


def test_wib_rollover_switches_days_at_midnight(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=AS_OF)
    detection_factory(zone, camera, detected_at=NEXT_WIB_MIDNIGHT)

    assert _counts(session, as_of=AS_OF)[0]["event_count"] == 1
    # Exactly midnight belongs to the new day.
    assert _counts(session, as_of=NEXT_WIB_MIDNIGHT)[0]["event_count"] == 1


def test_named_periods_ignore_the_wall_clock_and_use_as_of(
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
        assert _counts(session, period=period, as_of=AS_OF)[0]["event_count"] == 1
        assert (
            _counts(session, period=period, as_of=NEXT_WIB_MIDNIGHT)[0]["event_count"]
            == 0
        )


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
    detection_factory(zone, camera, detected_at=AS_OF)

    assert _counts(session)[0]["event_count"] == 1
    assert len(calls) == 1

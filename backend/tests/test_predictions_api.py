"""HTTP contracts for the P1–P3 occupancy prediction endpoints."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, insert, literal, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Camera, Detection, Zone

WIB = ZoneInfo("Asia/Jakarta")
DAY = date(2026, 3, 15)
SUMMARY = "/api/v1/predictions/summary"
TIMESERIES = "/api/v1/predictions/timeseries"
ZONES = "/api/v1/predictions/zones"
OCCUPANCY = "/api/v1/occupancy/timeseries"
OCCUPANCY_ZONES = "/api/v1/occupancy/zones"


def at(hour: int, minute: int = 0, *, days_ago: int = 0) -> datetime:
    return datetime.combine(
        DAY - timedelta(days=days_ago), time(hour, minute), tzinfo=WIB
    ).astimezone(UTC)


@pytest.fixture(autouse=True)
def frozen_now(monkeypatch, request):
    cutoff = getattr(request, "param", at(16, 35))
    monkeypatch.setattr("app.services.predictions.now_utc", lambda: cutoff)
    monkeypatch.setattr("app.services.occupancy.now_utc", lambda: cutoff)


def get_data(client: TestClient, path: str, **params: str | int | None) -> Any:
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"success", "data"}
    assert body["success"] is True
    return body["data"]


def add_entries(
    session: Session, zone: Zone, camera: Camera, count: int, detected_at: datetime,
    direction: str = "IN",
) -> None:
    # One insert statement even for exact threshold fixtures with thousands of rows.
    rows = select(
        literal("people_flow"), literal(detected_at), literal(zone.id),
        literal(camera.id), literal(direction),
    ).select_from(func.generate_series(1, count).table_valued("n"))
    session.execute(insert(Detection).from_select(
        ("kind", "detected_at", "zone_id", "camera_id", "direction"), rows
    ))
    session.commit()


def test_site_peak_uses_simultaneous_zone_values(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    a = zone_factory(name="Area A", capacity=10, sort_order=2)
    b = zone_factory(name="Area B", capacity=8, sort_order=1, type="entry_access")
    zone_factory(is_active=False)
    cam_a, cam_b = camera_factory(a), camera_factory(b)
    add_entries(session, a, cam_a, 9, at(8, 59, days_ago=1))
    add_entries(session, b, cam_b, 3, at(8, 59, days_ago=1))
    for _ in range(7):
        detection_factory(a, cam_a, detected_at=at(9, 59, days_ago=1), direction="OUT")
    add_entries(session, b, cam_b, 5, at(9, 59, days_ago=1))

    assert get_data(viewer_client, SUMMARY) == {
        "date": "2026-03-15",
        "capacity": 18,
        "predicted_peak": {
            "count": 12, "at": "2026-03-15T08:45:00+07:00", "utilization_pct": 66.7,
        },
        "zones_over_threshold": {
            "threshold_pct": 90, "count": 2, "total_zones": 2, "forecasted_zones": 2,
            "zones": [
                {"id": b.id, "name": "Area B", "predicted_utilization_pct": 100.0},
                {"id": a.id, "name": "Area A", "predicted_utilization_pct": 90.0},
            ],
        },
        "model_version": "v1.0",
        "generated_at": "2026-03-15T16:35:00+07:00",
    }

    bands = [(0, 0, 0)] * 8 + [(12, 11, 13)] + [(10, 9, 11)] * 15
    assert get_data(viewer_client, TIMESERIES, granularity="hour") == {
        "capacity": 18,
        "now": {"at": "2026-03-15T16:35:00+07:00", "actual": 0},
        "band_pct": 8,
        "series": [
            {
                "bucket_start": f"2026-03-15T{hour:02d}:00:00+07:00",
                # 10 people from yesterday until its 09:00 leaves the window.
                "actual": None if hour > 16 else 0 if hour > 7 else 10,
                "predicted": predicted, "lower": lower, "upper": upper,
            }
            for hour, (predicted, lower, upper) in enumerate(bands)
        ],
    }

    assert get_data(viewer_client, ZONES) == [
        {
            "zone": {"id": b.id, "name": "Area B", "type": "entry_access"},
            "capacity": 8,
            "current_count": 0,
            "predicted_peak": {"count": 8, "at": "2026-03-15T09:45:00+07:00"},
            "predicted_utilization_pct": 100.0,
            "status": "critical",
            "status_label": "Kritis",
        },
        {
            "zone": {"id": a.id, "name": "Area A", "type": "parking"},
            "capacity": 10,
            "current_count": 0,
            "predicted_peak": {"count": 9, "at": "2026-03-15T08:45:00+07:00"},
            "predicted_utilization_pct": 90.0,
            "status": "critical",
            "status_label": "Kritis",
        },
    ]


def test_status_thresholds_use_unrounded_utilization(
    viewer_client, zone_factory, camera_factory, session
):
    cases = [(10_000, 8499, "safe", "Aman"), (20, 17, "warning", "Waspada"),
             (10_000, 8999, "warning", "Waspada")]
    for capacity, count, _, _ in cases:
        zone = zone_factory(capacity=capacity)
        add_entries(session, zone, camera_factory(zone), count, at(8, 59, days_ago=1))

    rows = get_data(viewer_client, ZONES)
    assert [(row["predicted_peak"]["count"], row["status"], row["status_label"]) for row in rows] == [
        (count, status, label) for _, count, status, label in cases
    ]
    assert rows[1]["predicted_utilization_pct"] == 85.0
    assert get_data(viewer_client, SUMMARY)["zones_over_threshold"] == {
        "threshold_pct": 90, "count": 0, "total_zones": 3, "forecasted_zones": 3, "zones": [],
    }


@pytest.mark.parametrize(("override", "band_pct", "lower", "upper"), [
    (None, 8, 175, 205), (12, 12, 167, 213), (5, 5, 180, 200),
])
def test_tied_peaks_choose_earliest_quarter_and_bands_do_not_cap_counts(
    viewer_client, zone_factory, camera_factory, session, monkeypatch,
    override, band_pct, lower, upper,
):
    if override is not None:
        monkeypatch.setattr(settings, "predictions_band_pct", override)
    zone = zone_factory(capacity=100)
    add_entries(session, zone, camera_factory(zone), 190, at(8, 59, days_ago=1))

    peak = {"count": 190, "at": "2026-03-15T08:45:00+07:00"}
    assert get_data(viewer_client, SUMMARY)["predicted_peak"] == {**peak, "utilization_pct": 190.0}
    assert get_data(viewer_client, ZONES)[0]["predicted_peak"] == peak
    data = get_data(viewer_client, TIMESERIES)
    assert data["band_pct"] == band_pct
    assert [(p["predicted"], p["lower"], p["upper"]) for p in data["series"][9:11]] == [
        (190, lower, upper), (190, lower, upper),
    ]


def test_partial_forecasts_keep_actuals_and_known_zones(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    a = zone_factory(name="Known", capacity=1)
    b = zone_factory(name="Unknown", capacity=10)
    detection_factory(a, camera_factory(a), detected_at=at(8, 59, days_ago=1))
    detection_factory(b, camera_factory(b), detected_at=at(8, 59))

    summary = get_data(viewer_client, SUMMARY)
    assert summary["capacity"] == 11
    # The area total has its own history, even while one zone has none.
    assert summary["predicted_peak"] == {
        "count": 1, "at": "2026-03-15T08:45:00+07:00", "utilization_pct": 9.1,
    }
    critical = [{"id": a.id, "name": "Known", "predicted_utilization_pct": 100.0}]
    assert summary["zones_over_threshold"] == {
        "threshold_pct": 90, "count": 1, "total_zones": 2, "forecasted_zones": 1,
        "zones": critical,
    }

    series = get_data(viewer_client, TIMESERIES)
    assert series["capacity"] == 11
    assert series["series"][9] == {
        "bucket_start": "2026-03-15T09:00:00+07:00", "actual": 1,
        "predicted": 1, "lower": 1, "upper": 1,
    }

    # An unknown query parameter must not turn P3 into a single-zone feed.
    known, unknown = get_data(viewer_client, ZONES, zone_id=a.id)
    assert known["zone"]["id"] == a.id
    assert known["predicted_peak"] == {"count": 1, "at": "2026-03-15T08:45:00+07:00"}
    assert unknown == {
        "zone": {"id": b.id, "name": "Unknown", "type": "parking"},
        "capacity": 10,
        "current_count": 1,
        "predicted_peak": None,
        "predicted_utilization_pct": None,
        "status": None,
        "status_label": None,
    }

    scoped = get_data(viewer_client, SUMMARY, zone_id=a.id)
    assert scoped["capacity"] == 1
    assert scoped["predicted_peak"] == {
        "count": 1, "at": "2026-03-15T08:45:00+07:00", "utilization_pct": 100.0,
    }
    assert scoped["zones_over_threshold"] == {
        "threshold_pct": 90, "count": 1, "total_zones": 1, "forecasted_zones": 1,
        "zones": critical,
    }
    scoped_series = get_data(viewer_client, TIMESERIES, zone_id=a.id)
    assert scoped_series["capacity"] == 1
    assert scoped_series["now"] == {"at": "2026-03-15T16:35:00+07:00", "actual": 0}
    assert scoped_series["series"][9] == {
        "bucket_start": "2026-03-15T09:00:00+07:00", "actual": 0,
        "predicted": 1, "lower": 1, "upper": 1,
    }


def test_empty_database_has_zero_actuals_without_forecasts(viewer_client):
    summary = get_data(viewer_client, SUMMARY)
    assert summary["capacity"] == 0
    assert summary["predicted_peak"] is None
    assert summary["zones_over_threshold"] == {
        "threshold_pct": 90, "count": 0, "total_zones": 0, "forecasted_zones": 0, "zones": [],
    }
    assert get_data(viewer_client, ZONES) == []

    data = get_data(viewer_client, TIMESERIES)
    assert data["capacity"] == 0
    assert data["now"] == {"at": "2026-03-15T16:35:00+07:00", "actual": 0}
    assert [p["actual"] for p in data["series"]] == [0] * 17 + [None] * 7
    assert all(p["predicted"] is p["lower"] is p["upper"] is None for p in data["series"])


def test_recent_fallback_counts_quiet_days_as_empty(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    zone = zone_factory()
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(8, 59, days_ago=1), direction="OUT")
    add_entries(session, zone, camera, 10, at(8, 59, days_ago=3))
    detection_factory(zone, camera, detected_at=at(8, 59, days_ago=14))
    # Keeps every pause under seven days, so the zone does not start afresh.
    detection_factory(zone, camera, detected_at=at(12, days_ago=8), direction="IN")
    detection_factory(zone, camera, detected_at=at(12, 5, days_ago=8), direction="OUT")
    detection_factory(
        zone, camera, detected_at=at(8, 59, days_ago=2), kind="safe_zone_violation",
        direction=None, violation_type="safety_line",
    )

    assert get_data(viewer_client, TIMESERIES)["series"][9] == {
        "bucket_start": "2026-03-15T09:00:00+07:00", "actual": 0,
        "predicted": 1, "lower": 1, "upper": 1,  # 10 people on one of seven days
    }


@pytest.mark.parametrize("stray", [False, True])
def test_quiet_weekday_counts_as_empty_with_or_without_a_stray_crossing(
    viewer_client, zone_factory, camera_factory, detection_factory, stray
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for days_ago, count in ((28, 7), (21, 8), (7, 8), (1, 40)):
        for _ in range(count):
            detection_factory(zone, camera, detected_at=at(8, 30, days_ago=days_ago), direction="IN")
            detection_factory(zone, camera, detected_at=at(10, 30, days_ago=days_ago), direction="OUT")
    # In use on every other day, so only one weekday is quiet and the zone does not start afresh.
    for days_ago in set(range(1, 29)) - {28, 21, 14, 7, 1}:
        detection_factory(zone, camera, detected_at=at(12, days_ago=days_ago), direction="IN")
        detection_factory(zone, camera, detected_at=at(12, 5, days_ago=days_ago), direction="OUT")
    if stray:
        detection_factory(zone, camera, detected_at=at(22, days_ago=14), direction="IN")
        detection_factory(zone, camera, detected_at=at(22, 5, days_ago=14), direction="OUT")

    # (7 + 8 + 0 + 8) / 4 = 5.75
    assert get_data(viewer_client, TIMESERIES)["series"][8]["predicted"] == 6
    assert get_data(viewer_client, ZONES)[0]["predicted_peak"]["count"] == 6


def test_new_zone_ignores_days_before_its_first_crossing(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for _ in range(10):
        detection_factory(zone, camera, detected_at=at(8, 30, days_ago=3), direction="IN")
        detection_factory(zone, camera, detected_at=at(10, 30, days_ago=3), direction="OUT")

    assert get_data(viewer_client, TIMESERIES)["series"][8]["predicted"] == 3
    first_day = {"date": (DAY - timedelta(days=3)).isoformat()}
    assert {p["predicted"] for p in get_data(viewer_client, TIMESERIES, **first_day)["series"]} == {None}
    assert get_data(viewer_client, SUMMARY, **first_day)["predicted_peak"] is None


def test_zone_quiet_for_weeks_is_forecast_empty(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(8, 30, days_ago=40), direction="IN")
    detection_factory(zone, camera, detected_at=at(10, 30, days_ago=40), direction="OUT")

    summary = get_data(viewer_client, SUMMARY)
    assert summary["zones_over_threshold"]["forecasted_zones"] == 1
    assert summary["predicted_peak"]["count"] == 0
    assert [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]] == [0] * 24
    row, = get_data(viewer_client, ZONES)
    assert (row["status"], row["predicted_utilization_pct"]) == ("safe", 0.0)


def test_zone_in_use_again_after_a_long_break_is_forecast_from_its_return(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(8, 30, days_ago=60), direction="IN")
    detection_factory(zone, camera, detected_at=at(8, 40, days_ago=60), direction="OUT")
    for days in range(1, 7):
        add_entries(session, zone, camera, 9, at(8, 30, days_ago=days))
        add_entries(session, zone, camera, 9, at(10, 30, days_ago=days), "OUT")

    row, = get_data(viewer_client, ZONES)
    assert (row["predicted_peak"], row["status"]) == (
        {"count": 9, "at": "2026-03-15T08:30:00+07:00"}, "critical",
    )
    assert get_data(viewer_client, TIMESERIES)["series"][8]["predicted"] == 9
    # On the day of its return nothing says yet that it is back.
    row, = get_data(viewer_client, ZONES, date=(DAY - timedelta(days=6)).isoformat())
    assert (row["predicted_peak"]["count"], row["status"]) == (0, "safe")


@pytest.mark.parametrize(("last_day", "predicted"), [(13, 8), (12, 6)])
def test_seven_quiet_days_restart_a_zone_and_six_do_not(
    viewer_client, zone_factory, camera_factory, session, last_day, predicted
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for days in (*range(last_day, 41), *range(1, 6)):
        add_entries(session, zone, camera, 8, at(8, 30, days_ago=days))
        add_entries(session, zone, camera, 8, at(10, 30, days_ago=days), "OUT")

    # Five days of 8 since the return, or the weekdays: (0 + 8 + 8 + 8) / 4 = 6.
    assert get_data(viewer_client, TIMESERIES)["series"][8]["predicted"] == predicted


def test_actuals_use_exclusive_cutoffs_and_the_events_zone(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    a, b = zone_factory(), zone_factory()
    camera = camera_factory(a)
    detection_factory(a, camera, detected_at=at(8, 59, days_ago=1))
    for _ in range(2):
        detection_factory(a, camera, detected_at=at(14), direction="OUT")
    add_entries(session, a, camera, 3, at(15, 59))
    for stamp in (at(16), at(16, 34), at(16, 35), at(16, 36)):
        detection_factory(a, camera, detected_at=stamp)
    camera.zone_id = b.id
    session.commit()

    data = get_data(viewer_client, TIMESERIES, zone_id=a.id)
    assert data["series"][15]["actual"] == 3
    assert data["series"][16] == {
        "bucket_start": "2026-03-15T16:00:00+07:00", "actual": 5,
        "predicted": 1, "lower": 1, "upper": 1,
    }
    assert data["series"][17]["actual"] is None
    assert data["now"] == {"at": "2026-03-15T16:35:00+07:00", "actual": 5}
    old_zone, new_zone = get_data(viewer_client, ZONES)
    assert old_zone["zone"]["id"] == a.id
    assert old_zone["current_count"] == 5
    assert old_zone["predicted_peak"] == {"count": 1, "at": "2026-03-15T08:45:00+07:00"}
    assert new_zone["zone"]["id"] == b.id
    assert new_zone["current_count"] == 0
    assert new_zone["predicted_peak"] is None


@pytest.mark.parametrize("frozen_now", [at(16).replace(microsecond=250_000)], indirect=True)
def test_now_marker_reports_the_exact_actual_cutoff(
    viewer_client, zone_factory, camera_factory, detection_factory,
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for microsecond in (100_000, 250_000):
        detection_factory(zone, camera, detected_at=at(16).replace(microsecond=microsecond))

    data = get_data(viewer_client, TIMESERIES)
    assert data["series"][16]["actual"] == 1
    assert data["now"] == {"at": "2026-03-15T16:00:00.250000+07:00", "actual": 1}


@pytest.mark.parametrize("frozen_now", [at(16, 35), at(16), at(0)], indirect=True)
def test_actuals_match_the_occupancy_chart(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    zone = zone_factory()
    camera = camera_factory(zone)
    add_entries(session, zone, camera, 4, at(23, 30, days_ago=1))
    add_entries(session, zone, camera, 175, at(6, 30))
    for _ in range(5):
        detection_factory(zone, camera, detected_at=at(16), direction="OUT")

    data = get_data(viewer_client, TIMESERIES)
    actuals = {p["bucket_start"]: p["actual"] for p in data["series"]}
    chart = get_data(viewer_client, OCCUPANCY, period="today", granularity="hour")["series"]
    assert {start: count for start, count in actuals.items() if count is not None} == {
        p["bucket_start"]: p["occupancy"] for p in chart
    }
    assert data["now"]["actual"] == chart[-1]["occupancy"]


def test_hourly_points_hold_the_count_at_the_end_of_the_hour(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    zone = zone_factory()
    camera = camera_factory(zone)
    add_entries(session, zone, camera, 3, at(8, 30, days_ago=1))
    for _ in range(3):
        detection_factory(zone, camera, detected_at=at(10, 30, days_ago=1), direction="OUT")
    add_entries(session, zone, camera, 175, at(6, 30))

    data = get_data(viewer_client, TIMESERIES)
    assert [p["actual"] for p in data["series"]] == [0] * 6 + [175] * 11 + [None] * 7
    assert data["now"]["actual"] == 175
    assert [p["predicted"] for p in data["series"]] == [0] * 8 + [3] * 2 + [0] * 14


@pytest.mark.parametrize(
    ("frozen_now", "generated_at", "current_count"),
    [
        (at(0), "2026-03-15T00:00:00+07:00", 3),
        (at(0, 15), "2026-03-15T00:15:00+07:00", 4),
    ],
    indirect=["frozen_now"],
)
def test_wib_day_rollover_and_historical_end_exclude_next_midnight(
    viewer_client, zone_factory, camera_factory, detection_factory, session,
    generated_at, current_count,
):
    zone = zone_factory()
    camera = camera_factory(zone)
    add_entries(session, zone, camera, 4, at(8, 59, days_ago=2))
    for stamp in (
        at(0, days_ago=1), at(22, 59, days_ago=1), at(23, 59, days_ago=1),
        at(0), at(0, 15),
    ):
        detection_factory(zone, camera, detected_at=stamp)

    # It is still March 14 in UTC, but March 15 in WIB.
    assert get_data(viewer_client, SUMMARY)["date"] == "2026-03-15"
    today = get_data(viewer_client, TIMESERIES)
    assert today["series"][0]["bucket_start"] == "2026-03-15T00:00:00+07:00"
    assert today["series"][0]["actual"] == current_count
    assert today["series"][1]["actual"] is None
    assert today["now"] == {"at": generated_at, "actual": current_count}
    assert get_data(viewer_client, ZONES)[0]["current_count"] == current_count

    params = {"date": "2026-03-14"}
    summary = get_data(viewer_client, SUMMARY, **params)
    assert summary["date"] == "2026-03-14"
    assert summary["generated_at"] == generated_at
    assert summary["predicted_peak"] == {
        "count": 4, "at": "2026-03-14T08:45:00+07:00", "utilization_pct": 40.0,
    }
    history = get_data(viewer_client, TIMESERIES, **params)
    assert history["now"] is None
    assert [p["actual"] for p in history["series"]] == [5] * 8 + [1] * 14 + [2] + [3]
    assert history["series"][23] == {
        "bucket_start": "2026-03-14T23:00:00+07:00", "actual": 3,
        "predicted": 4, "lower": 4, "upper": 4,
    }
    historical_zone, = get_data(viewer_client, ZONES, **params)
    assert historical_zone["current_count"] == 3
    assert historical_zone["predicted_peak"] == {"count": 4, "at": "2026-03-14T08:45:00+07:00"}


@pytest.mark.parametrize(
    ("target_date", "sample_at", "midnight", "eight_am", "peak_at"),
    [
        pytest.param(
            "1900-01-01",
            datetime(1899, 12, 31, 1, 52, 47, tzinfo=UTC),
            "1899-12-31T16:52:48+00:00",
            "1900-01-01T00:52:48+00:00",
            "1900-01-01T01:37:48+00:00",
            id="second-offset",
        ),
        pytest.param(
            "1951-01-01",
            datetime(1950, 12, 31, 1, 29, 59, tzinfo=UTC),
            "1951-01-01T00:00:00+07:30",
            "1951-01-01T08:00:00+07:30",
            "1951-01-01T08:45:00+07:30",
            id="minute-offset",
        ),
    ],
)
def test_historical_prediction_timestamps_preserve_wib_slots(
    viewer_client, zone_factory, camera_factory, detection_factory,
    target_date, sample_at, midnight, eight_am, peak_at,
):
    empty = get_data(viewer_client, TIMESERIES, date=target_date)
    assert empty["series"][0]["bucket_start"] == midnight
    assert empty["series"][0]["predicted"] is None

    zone = zone_factory()
    # The prior day's entry is at 08:59:59 WIB.
    detection_factory(zone, camera_factory(zone), detected_at=sample_at)

    summary = get_data(viewer_client, SUMMARY, date=target_date)
    assert summary["date"] == target_date
    assert summary["predicted_peak"]["count"] == 1
    assert summary["predicted_peak"]["at"] == peak_at

    bucket = get_data(viewer_client, TIMESERIES, date=target_date)["series"][8]
    assert bucket["bucket_start"] == eight_am
    assert bucket["predicted"] == 1

    row, = get_data(viewer_client, ZONES, date=target_date)
    assert row["predicted_peak"] == {"count": 1, "at": peak_at}


@pytest.mark.parametrize("path", [SUMMARY, TIMESERIES, ZONES])
def test_prediction_reads_require_bearer_and_allow_both_roles(
    client, viewer_client, admin_client, path
):
    get_data(viewer_client, path)
    get_data(admin_client, path)
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("path", [SUMMARY, TIMESERIES])
def test_zone_filters_reject_missing_and_inactive_zones(viewer_client, zone_factory, path):
    active = zone_factory(capacity=3)
    inactive = zone_factory(is_active=False)
    assert get_data(viewer_client, path, zone_id=active.id)["capacity"] == 3
    for zone_id in (inactive.id, 2_147_483_647):
        response = viewer_client.get(path, params={"zone_id": zone_id})
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


def assert_invalid_query(client: TestClient, path: str, field: str, value: str | int) -> None:
    response = client.get(path, params={field: value})
    assert response.status_code == 400, response.text
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize("path", [SUMMARY, TIMESERIES, ZONES])
@pytest.mark.parametrize("value", ["20260315", "2026-02-30", "2026-03-16", "0001-01-20", "0001-02-05"])
def test_invalid_target_dates_return_field_details(viewer_client, path, value):
    assert_invalid_query(viewer_client, path, "date", value)


@pytest.mark.parametrize("path", [SUMMARY, TIMESERIES, ZONES])
def test_earliest_accepted_target_date(viewer_client, zone_factory, path):
    zone_factory()
    get_data(viewer_client, path, date="0001-02-06")


@pytest.mark.parametrize("path", [SUMMARY, TIMESERIES])
@pytest.mark.parametrize("value", [0, 2_147_483_648])
def test_out_of_range_zone_ids_return_field_details(viewer_client, path, value):
    assert_invalid_query(viewer_client, path, "zone_id", value)


def test_nonhourly_granularity_returns_field_details(viewer_client):
    assert_invalid_query(viewer_client, TIMESERIES, "granularity", "30m")


def test_area_forecast_nets_gates_and_ignores_zones_without_history(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    gate_in = zone_factory(name="Masuk", capacity=10, type="entry_access")
    gate_out = zone_factory(name="Keluar", capacity=10, type="exit_access")
    zone_factory(name="Parkir", capacity=80)
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    for zone, camera, direction, count, detected_at in (
        (gate_in, cam_in, "IN", 6, at(7, 30, days_ago=1)),
        (gate_out, cam_out, "OUT", 4, at(12, 30, days_ago=1)),
        (gate_in, cam_in, "IN", 5, at(7, 30)),
        (gate_out, cam_out, "OUT", 2, at(8, 30)),
    ):
        for _ in range(count):
            detection_factory(zone, camera, detected_at=detected_at, direction=direction)

    summary = get_data(viewer_client, SUMMARY)
    assert summary["predicted_peak"] == {
        "count": 6, "at": "2026-03-15T07:30:00+07:00", "utilization_pct": 6.0,
    }
    assert summary["zones_over_threshold"]["forecasted_zones"] == 2

    data = get_data(viewer_client, TIMESERIES)
    # Yesterday held 6 from 07:30 and 6 - 4 from 12:30. Those 2 stay overnight, then
    # count as empty: today holds 5, then 5 - 2.
    assert [p["predicted"] for p in data["series"]] == [0] * 7 + [6] * 5 + [2] * 12
    assert [p["actual"] for p in data["series"]] == [2] * 7 + [5] + [3] * 9 + [None] * 7
    assert data["now"]["actual"] == 3


def test_area_forecast_keeps_each_zones_own_sample_days(
    viewer_client, zone_factory, camera_factory, session
):
    settled = zone_factory(name="Lama", capacity=50)
    added = zone_factory(name="Baru", capacity=50)
    cam_settled, cam_added = camera_factory(settled), camera_factory(added)
    for weeks in (1, 2, 3, 4):
        add_entries(session, settled, cam_settled, 10, at(8, 59, days_ago=7 * weeks))
    # The new camera has no matching weekdays yet, so its zone averages recent days.
    for days in (1, 2):
        add_entries(session, added, cam_added, 40, at(8, 59, days_ago=days))

    # Two days ago's 40 never left, so yesterday they still counted at 08:59:
    # (40 + 80) / 2. The settled zone's 10 only count from the quarter's end: 40 + 10.
    assert get_data(viewer_client, SUMMARY)["predicted_peak"] == {
        "count": 60, "at": "2026-03-15T08:45:00+07:00", "utilization_pct": 60.0,
    }


def test_area_peak_leaves_out_a_zone_that_empties_as_the_new_one_fills(
    viewer_client, zone_factory, camera_factory, session
):
    settled, added = zone_factory(capacity=50), zone_factory(capacity=50)
    cam_settled, cam_added = camera_factory(settled), camera_factory(added)
    for weeks in (1, 2, 3, 4):
        add_entries(session, settled, cam_settled, 10, at(7, days_ago=7 * weeks))
        add_entries(session, settled, cam_settled, 10, at(8, 59, days_ago=7 * weeks), "OUT")
    for days in (1, 2):
        add_entries(session, added, cam_added, 40, at(8, 59, days_ago=days))

    # (40 + 80) / 2 as above. The settled zone's 10 are gone by the quarter's end.
    assert get_data(viewer_client, SUMMARY)["predicted_peak"] == {
        "count": 60, "at": "2026-03-15T08:45:00+07:00", "utilization_pct": 60.0,
    }


def test_area_forecast_counts_a_new_cameras_night_shift(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    day, night = zone_factory(name="Siang"), zone_factory(name="Malam")
    cam_day, cam_night = camera_factory(day), camera_factory(night)
    events = []
    for weeks in (1, 2, 3, 4):
        events += [(day, cam_day, at(8, days_ago=7 * weeks), "IN", 10), (day, cam_day, at(17, days_ago=7 * weeks), "OUT", 10)]
    # This camera is 8 days old, so three of the area's four weekdays predate it.
    for days in range(1, 9):
        events += [(night, cam_night, at(6, days_ago=days), "OUT", 5), (night, cam_night, at(22, days_ago=days), "IN", 5)]
    for zone, camera, stamp, direction, count in events:
        for _ in range(count):
            detection_factory(zone, camera, detected_at=stamp, direction=direction)

    predicted = [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]]
    assert predicted == [5] * 6 + [0] * 2 + [10] * 9 + [0] * 5 + [5] * 2
    assert predicted == [
        sum(counts) for counts in zip(*(
            [p["predicted"] for p in get_data(viewer_client, TIMESERIES, zone_id=zone.id)["series"]]
            for zone in (day, night)
        ), strict=True)
    ]


def test_peaks_inside_an_hour_are_found_and_may_exceed_the_line(
    viewer_client, zone_factory, camera_factory, session
):
    zone = zone_factory(capacity=40)
    camera = camera_factory(zone)
    for days in range(1, 29):
        add_entries(session, zone, camera, 30, at(8, 10, days_ago=days))
        add_entries(session, zone, camera, 30, at(8, 50, days_ago=days), "OUT")

    peak = {"count": 30, "at": "2026-03-15T08:00:00+07:00"}
    assert get_data(viewer_client, SUMMARY)["predicted_peak"] == {**peak, "utilization_pct": 75.0}
    row, = get_data(viewer_client, ZONES)
    assert (row["predicted_peak"], row["status"]) == (peak, "safe")
    assert [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]] == [0] * 24
    yesterday = viewer_client.get(OCCUPANCY_ZONES, params={"period": "yesterday"}).json()
    assert yesterday["data"][0]["peak"]["count"] == 30


def test_peak_time_is_the_start_of_its_quarter(viewer_client, zone_factory, camera_factory, session):
    zone = zone_factory()
    camera = camera_factory(zone)
    for days in range(1, 29):
        add_entries(session, zone, camera, 5, at(17, 20, days_ago=days))
        add_entries(session, zone, camera, 5, at(19, days_ago=days), "OUT")

    for peak in (get_data(viewer_client, SUMMARY), get_data(viewer_client, ZONES)[0]):
        assert peak["predicted_peak"]["at"] == "2026-03-15T17:15:00+07:00"


def test_peaks_at_different_quarters_are_averaged_not_added(
    viewer_client, zone_factory, camera_factory, session
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    for days, minute in ((2, 5), (1, 20)):
        add_entries(session, zone, camera, 11, at(8, minute, days_ago=days))
        add_entries(session, zone, camera, 11, at(8, minute + 5, days_ago=days), "OUT")

    # (11 + 0) / 2 = 5.5
    assert get_data(viewer_client, SUMMARY)["predicted_peak"] == {
        "count": 6, "at": "2026-03-15T08:00:00+07:00", "utilization_pct": 60.0,
    }


def test_area_peak_nets_gates_inside_the_quarter(viewer_client, zone_factory, camera_factory, session):
    gate_in, gate_out = zone_factory(type="entry_access"), zone_factory(type="exit_access")
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    for days in range(1, 29):
        add_entries(session, gate_in, cam_in, 10, at(8, 2, days_ago=days))
        add_entries(session, gate_out, cam_out, 10, at(8, 7, days_ago=days), "OUT")

    def peak() -> tuple[int, str]:
        data = get_data(viewer_client, SUMMARY)["predicted_peak"]
        return data["count"], data["at"]

    assert peak() == (10, "2026-03-15T08:00:00+07:00")
    assert [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]] == [0] * 24

    added = zone_factory()
    cam_added = camera_factory(added)
    for days in (1, 2):
        add_entries(session, added, cam_added, 4, at(8, days_ago=days))
        add_entries(session, added, cam_added, 4, at(9, 30, days_ago=days), "OUT")
    assert peak() == (14, "2026-03-15T08:00:00+07:00")


@pytest.mark.parametrize(("monday_out", "other_in", "other_out"), [
    pytest.param((17, 20), (8, 0), (17, 10), id="leaving-in-the-quarter"),
    pytest.param((17, 40), (17, 16), (17, 29), id="crowd-inside-one-quarter"),
])
def test_area_peak_counts_a_crowd_once_when_zones_sample_different_days(
    viewer_client, zone_factory, camera_factory, session, monday_out, other_in, other_out
):
    settled, added = zone_factory(), zone_factory()
    cam_settled, cam_added = camera_factory(settled), camera_factory(added)
    monday = 6  # days ago; the settled zone averages the Mondays before, the area the last three days
    for days in range(1, 29):
        entry, leave = (other_in, other_out) if days % 7 else ((8, 0), monday_out)
        add_entries(session, settled, cam_settled, 100, at(*entry, days_ago=monday + days))
        add_entries(session, settled, cam_settled, 100, at(*leave, days_ago=monday + days), "OUT")
    for days in (1, 2, 3):
        add_entries(session, added, cam_added, 1, at(8, days_ago=monday + days))
        add_entries(session, added, cam_added, 1, at(18, days_ago=monday + days), "OUT")

    peak = get_data(viewer_client, SUMMARY, date="2026-03-09")["predicted_peak"]
    assert (peak["count"], peak["at"]) == (101, "2026-03-09T08:00:00+07:00")


def test_peak_is_never_below_the_line_on_uneven_days(
    viewer_client, zone_factory, camera_factory, session
):
    crew, visitors = zone_factory(), zone_factory()
    cam_crew, cam_visitors = camera_factory(crew), camera_factory(visitors)
    for weeks, size in enumerate((4, 4, 5, 5), start=1):
        # The crew stays from the evening before the sample day to the morning after it.
        add_entries(session, crew, cam_crew, size, at(22, days_ago=7 * weeks + 1))
        add_entries(session, crew, cam_crew, size, at(6, days_ago=7 * weeks - 1), "OUT")
        # Visitors come at another hour each week, the only crossings on that day.
        add_entries(session, visitors, cam_visitors, 8, at(8 + weeks, 10, days_ago=7 * weeks))
        add_entries(session, visitors, cam_visitors, 8, at(8 + weeks, 50, days_ago=7 * weeks), "OUT")

    predicted = [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]]
    # The crew averages 4.5. After 22:00 the evening before leaves the window, so it
    # counts as empty.
    assert predicted == [4] * 22 + [0] * 2
    peak = get_data(viewer_client, SUMMARY)["predicted_peak"]
    assert peak["count"] >= max(predicted)
    # One week adds 8 visitors at 09:10: 4.5 + 8 / 4 = 6.5.
    assert (peak["count"], peak["at"]) == (6, "2026-03-15T09:00:00+07:00")
    assert [row["predicted_peak"]["count"] for row in get_data(viewer_client, ZONES)] == [4, 2]


def test_area_with_one_zone_matches_its_zone_filter(
    viewer_client, zone_factory, camera_factory, detection_factory, session
):
    zone = zone_factory()
    zone_factory(name="Tanpa arus")
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(10, 30, days_ago=1), direction="OUT")
    add_entries(session, zone, camera, 6, at(8, 59, days_ago=1))
    add_entries(session, zone, camera, 9, at(20, 59, days_ago=3))

    area = get_data(viewer_client, TIMESERIES)["series"]
    assert area == get_data(viewer_client, TIMESERIES, zone_id=zone.id)["series"]
    assert max(p["predicted"] for p in area) > 0


def test_area_forecast_fades_a_zone_that_stopped_recording(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    day, stopped = zone_factory(name="Siang"), zone_factory(name="Malam")
    cam_day, cam_stopped = camera_factory(day), camera_factory(stopped)
    events = []
    for weeks in (1, 2, 3, 4):
        events += [(day, cam_day, at(7, days_ago=7 * weeks), "IN", 8), (day, cam_day, at(17, days_ago=7 * weeks), "OUT", 8)]
    # Night shifts until 10 days ago: inside three of the four weekly samples.
    for days in range(10, 30):
        events += [(stopped, cam_stopped, at(6, days_ago=days), "OUT", 4), (stopped, cam_stopped, at(22, days_ago=days), "IN", 4)]
    for zone, camera, stamp, direction, count in events:
        for _ in range(count):
            detection_factory(zone, camera, detected_at=stamp, direction=direction)

    predicted = [p["predicted"] for p in get_data(viewer_client, TIMESERIES)["series"]]
    assert predicted == [3] * 6 + [0] + [8] * 10 + [0] * 5 + [3] * 2
    assert get_data(viewer_client, SUMMARY)["zones_over_threshold"]["forecasted_zones"] == 2

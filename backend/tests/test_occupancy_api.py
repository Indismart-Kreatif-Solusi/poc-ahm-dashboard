"""HTTP contract for the O1–O3 occupancy endpoints."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from c6_helpers import committed_auth, master_rows
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.time import iso_wib
from app.database import get_session
from app.main import app
from app.models import Detection, Zone
from app.services import master

WIB = ZoneInfo("Asia/Jakarta")
DAY = date(2026, 3, 15)
AS_OF = datetime.combine(DAY, time(16, 35), tzinfo=WIB).astimezone(UTC)

SUMMARY = "/api/v1/occupancy/summary"
ZONES = "/api/v1/occupancy/zones"
TIMESERIES = "/api/v1/occupancy/timeseries"
PATHS = [SUMMARY, ZONES, TIMESERIES]


def at(hour: int, minute: int = 0, *, days_ago: int = 0) -> datetime:
    day = DAY - timedelta(days=days_ago)
    return datetime.combine(day, time(hour, minute), tzinfo=WIB).astimezone(UTC)


@pytest.fixture
def frozen_now(monkeypatch, request):
    cutoff = getattr(request, "param", AS_OF)
    monkeypatch.setattr("app.services.occupancy.now_utc", lambda: cutoff)
    return cutoff


@pytest.fixture
def scenario(zone_factory, camera_factory, detection_factory, frozen_now):
    """Three zones, four cameras, and flows today plus a previous day."""
    a = zone_factory(name="Area Tengah", capacity=20, sort_order=2)
    b = zone_factory(name="Area Timur", capacity=5, sort_order=1)
    c = zone_factory(name="Area Barat", capacity=25, sort_order=3)
    cam_a = camera_factory(a, code="CAM-02", is_online=True)
    cam_a_off = camera_factory(a, code="CAM-10", is_active=False)
    cam_b = camera_factory(b, code="CAM-03", is_online=True)
    cam_c = camera_factory(c, code="CAM-04")

    for _ in range(4):
        detection_factory(a, cam_a, detected_at=at(10), direction="IN")
    detection_factory(a, cam_a, detected_at=at(12), direction="OUT")
    for _ in range(3):
        detection_factory(a, cam_a, detected_at=at(16), direction="IN")
    detection_factory(a, cam_a, detected_at=at(16, 30), direction="IN")
    for _ in range(5):
        detection_factory(b, cam_b, detected_at=at(9), direction="IN")

    for _ in range(6):
        detection_factory(a, cam_a, detected_at=at(12, days_ago=1), direction="IN")
    for _ in range(4):
        detection_factory(b, cam_b, detected_at=at(12, days_ago=1), direction="IN")
    for zone, camera, count in ((a, cam_a, 6), (b, cam_b, 4)):
        for _ in range(count):
            detection_factory(zone, camera, detected_at=at(17, days_ago=1), direction="OUT")

    return {
        "a": a,
        "b": b,
        "c": c,
        "cam_a": cam_a,
        "cam_a_off": cam_a_off,
        "cam_b": cam_b,
        "cam_c": cam_c,
    }


def test_summary_exact_envelope(viewer_client, scenario):
    b = scenario["b"]
    response = viewer_client.get(SUMMARY)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {
            "as_of": iso_wib(AS_OF),
            "current_count": 12,
            "capacity": 50,
            "utilization_pct": 24.0,
            "change_15m_pct": 9.1,
            "peak": {"count": 12, "at": iso_wib(at(16, 30))},
            "highest_zone": {
                "id": b.id,
                "name": "Area Timur",
                "utilization_pct": 100.0,
            },
            "entries": {"count": 13, "change_pct_vs_previous": 30.0},
            "exits": {"count": 1},
            "zones_over_threshold": {
                "threshold_pct": 85,
                "count": 1,
                "total_zones": 3,
                "zones": [
                    {"id": b.id, "name": "Area Timur", "utilization_pct": 100.0}
                ],
            },
            "cameras": {"online": 2, "total": 4},
        },
    }


def test_zones_exact_envelope(viewer_client, scenario):
    a, b, c = scenario["a"], scenario["b"], scenario["c"]
    response = viewer_client.get(ZONES)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [
            {
                "zone": {
                    "id": b.id,
                    "name": "Area Timur",
                    "type": "parking",
                    "type_label": "Parkir",
                },
                "capacity": 5,
                "current_count": 5,
                "utilization_pct": 100.0,
                "share_of_total_pct": 41.7,
                "status": "critical",
                "status_label": "Kritis",
                "peak": {"count": 5, "at": iso_wib(at(9))},
                "cameras": [
                    {
                        "id": scenario["cam_b"].id,
                        "code": "CAM-03",
                        "status": "online",
                    }
                ],
            },
            {
                "zone": {
                    "id": a.id,
                    "name": "Area Tengah",
                    "type": "parking",
                    "type_label": "Parkir",
                },
                "capacity": 20,
                "current_count": 7,
                "utilization_pct": 35.0,
                "share_of_total_pct": 58.3,
                "status": "safe",
                "status_label": "Aman",
                "peak": {"count": 7, "at": iso_wib(at(16, 30))},
                "cameras": [
                    {
                        "id": scenario["cam_a"].id,
                        "code": "CAM-02",
                        "status": "online",
                    },
                    {
                        "id": scenario["cam_a_off"].id,
                        "code": "CAM-10",
                        "status": "offline",
                    },
                ],
            },
            {
                "zone": {
                    "id": c.id,
                    "name": "Area Barat",
                    "type": "parking",
                    "type_label": "Parkir",
                },
                "capacity": 25,
                "current_count": 0,
                "utilization_pct": 0.0,
                "share_of_total_pct": 0.0,
                "status": "safe",
                "status_label": "Aman",
                "peak": None,
                "cameras": [
                    {
                        "id": scenario["cam_c"].id,
                        "code": "CAM-04",
                        "status": "offline",
                    }
                ],
            },
        ],
        "meta": {
            "as_of": iso_wib(AS_OF),
            "total_current": 12,
            "total_capacity": 50,
        },
    }


def test_timeseries_exact_series(viewer_client, scenario):
    response = viewer_client.get(TIMESERIES)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"success", "data"}
    assert body["success"] is True
    data = body["data"]
    assert set(data) == {"granularity", "now", "series"}
    series = data["series"]
    for item in series:
        assert set(item) == {"bucket_start", "in", "out", "occupancy"}
    assert data["granularity"] == "hour"
    assert data["now"] == iso_wib(AS_OF)
    assert len(series) == 17
    assert [item["bucket_start"] for item in series] == [
        iso_wib(at(hour)) for hour in range(17)
    ]
    assert all(item["bucket_start"].endswith("+07:00") for item in series)
    assert series[-1]["bucket_start"] == iso_wib(at(16))
    assert series[-1]["bucket_start"] <= data["now"]

    by_start = {item["bucket_start"]: item for item in series}
    assert by_start[iso_wib(at(9))] == {
        "bucket_start": iso_wib(at(9)),
        "in": 5,
        "out": 0,
        "occupancy": 5,
    }
    assert by_start[iso_wib(at(10))] == {
        "bucket_start": iso_wib(at(10)),
        "in": 4,
        "out": 0,
        "occupancy": 9,
    }
    assert by_start[iso_wib(at(11))]["occupancy"] == 9
    assert by_start[iso_wib(at(12))] == {
        "bucket_start": iso_wib(at(12)),
        "in": 0,
        "out": 1,
        "occupancy": 8,
    }
    assert by_start[iso_wib(at(16))] == {
        "bucket_start": iso_wib(at(16)),
        "in": 4,
        "out": 0,
        "occupancy": 12,
    }


def test_empty_database_fallbacks(viewer_client, frozen_now):
    summary = viewer_client.get(SUMMARY)
    assert summary.status_code == 200
    assert summary.json() == {
        "success": True,
        "data": {
            "as_of": iso_wib(AS_OF),
            "current_count": 0,
            "capacity": 0,
            "utilization_pct": 0.0,
            "change_15m_pct": None,
            "peak": None,
            "highest_zone": {"id": 0, "name": "-", "utilization_pct": 0.0},
            "entries": {"count": 0, "change_pct_vs_previous": None},
            "exits": {"count": 0},
            "zones_over_threshold": {
                "threshold_pct": 85,
                "count": 0,
                "total_zones": 0,
                "zones": [],
            },
            "cameras": {"online": 0, "total": 0},
        },
    }

    zones = viewer_client.get(ZONES)
    assert zones.status_code == 200
    assert zones.json() == {
        "success": True,
        "data": [],
        "meta": {
            "as_of": iso_wib(AS_OF),
            "total_current": 0,
            "total_capacity": 0,
        },
    }

    today = viewer_client.get(TIMESERIES)
    assert today.status_code == 200
    today_data = today.json()["data"]
    assert today_data["granularity"] == "hour"
    assert today_data["now"] == iso_wib(AS_OF)
    assert [item["bucket_start"] for item in today_data["series"]] == [
        iso_wib(at(hour)) for hour in range(17)
    ]
    assert all(
        item["in"] == 0 and item["out"] == 0 and item["occupancy"] == 0
        for item in today_data["series"]
    )
    assert all(
        item["bucket_start"] <= today_data["now"]
        for item in today_data["series"]
    )


@pytest.mark.parametrize("path", PATHS)
def test_entirely_future_custom_range_is_invalid(viewer_client, frozen_now, path):
    tomorrow = (DAY + timedelta(days=1)).isoformat()
    response = viewer_client.get(
        path,
        params={"period": "custom", "start_date": tomorrow, "end_date": tomorrow},
    )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "start_date"


def test_zone_filter_scopes_summary_zones_and_timeseries(viewer_client, scenario):
    a = scenario["a"]
    params = {"zone_id": a.id}

    summary = viewer_client.get(SUMMARY, params=params).json()["data"]
    assert summary["current_count"] == 7
    assert summary["capacity"] == 20
    assert summary["utilization_pct"] == 35.0
    assert summary["highest_zone"] == {
        "id": a.id,
        "name": "Area Tengah",
        "utilization_pct": 35.0,
    }
    assert summary["zones_over_threshold"] == {
        "threshold_pct": 85,
        "count": 0,
        "total_zones": 1,
        "zones": [],
    }
    assert summary["cameras"] == {"online": 1, "total": 2}

    zones = viewer_client.get(ZONES, params=params).json()
    assert len(zones["data"]) == 1
    assert zones["data"][0]["zone"]["id"] == a.id
    assert zones["meta"]["total_current"] == 7
    assert zones["meta"]["total_capacity"] == 20

    series = viewer_client.get(TIMESERIES, params=params).json()["data"]["series"]
    assert sum(item["in"] for item in series) == 8
    assert series[-1]["occupancy"] == 7


@pytest.mark.parametrize("path", PATHS)
def test_zone_filter_rejects_missing_and_inactive_zone(
    viewer_client, zone_factory, path
):
    missing = viewer_client.get(path, params={"zone_id": 999999})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    inactive = zone_factory(is_active=False)
    hidden = viewer_client.get(path, params={"zone_id": inactive.id})
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("path", PATHS)
def test_occupancy_routes_require_bearer_token(client, path):
    response = client.get(path)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("path", PATHS)
def test_viewer_can_read_occupancy(viewer_client, path):
    assert viewer_client.get(path).status_code == 200


@pytest.mark.parametrize(
    ("path", "params", "field"),
    [
        (SUMMARY, {"period": "arbitrary"}, "period"),
        (ZONES, {"period": "arbitrary"}, "period"),
        (TIMESERIES, {"granularity": "week"}, "granularity"),
        (TIMESERIES, {"period": "custom"}, "period"),
        (TIMESERIES, {"period": "custom", "start_date": "2026-03-01"}, "period"),
        (TIMESERIES, {"period": "custom", "end_date": "2026-03-01"}, "period"),
        (
            SUMMARY,
            {
                "period": "custom",
                "start_date": "2026-03-02",
                "end_date": "2026-03-01",
            },
            "start_date",
        ),
        (
            SUMMARY,
            {
                "period": "custom",
                "start_date": "2026-01-01",
                "end_date": "2026-04-01",
            },
            "end_date",
        ),
        (SUMMARY, {"zone_id": 0}, "zone_id"),
        (SUMMARY, {"zone_id": 2147483648}, "zone_id"),
    ],
)
def test_invalid_queries_return_validation_details(viewer_client, path, params, field):
    response = viewer_client.get(path, params=params)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("field", ["start_date", "end_date"])
@pytest.mark.parametrize("value", ["2026-03-15T00:00:00Z", "20260315"])
def test_occupancy_rejects_noncanonical_dates(viewer_client, frozen_now, path, field, value):
    params = {"period": "custom", "start_date": DAY.isoformat(), "end_date": DAY.isoformat()}
    params[field] = value
    response = viewer_client.get(path, params=params)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


def test_future_stamped_rows_do_not_affect_occupancy(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=at(17), direction="IN")
    detection_factory(zone, camera, detected_at=at(9, days_ago=-1), direction="IN")

    summary = viewer_client.get(SUMMARY).json()["data"]
    assert summary["current_count"] == 0
    assert summary["entries"] == {"count": 0, "change_pct_vs_previous": None}
    assert summary["exits"] == {"count": 0}
    assert summary["peak"] is None

    row = viewer_client.get(ZONES).json()["data"][0]
    assert row["current_count"] == 0
    assert row["peak"] is None

    series = viewer_client.get(TIMESERIES).json()["data"]["series"]
    assert all(item["in"] == 0 and item["out"] == 0 for item in series)
    assert series[-1]["occupancy"] == 0


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("frozen_now", [at(16).replace(microsecond=250_000)], indirect=True)
def test_occupancy_preserves_timestamp_precision(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now, path
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for microsecond in (100_000, 250_000, 300_000):
        detection_factory(
            zone, camera, detected_at=at(16).replace(microsecond=microsecond), direction="IN"
        )

    response = viewer_client.get(path)
    assert response.status_code == 200
    body = response.json()
    data = body["data"]
    expected_cutoff = "2026-03-15T16:00:00.250000+07:00"
    expected_peak = "2026-03-15T16:00:00.100000+07:00"

    if path == SUMMARY:
        assert data["current_count"] == data["entries"]["count"] == data["peak"]["count"] == 1
        cutoff = data["as_of"]
        assert (cutoff, data["peak"]["at"]) == (expected_cutoff, expected_peak)
    elif path == ZONES:
        (row,) = data
        assert body["meta"]["total_current"] == row["current_count"] == row["peak"]["count"] == 1
        cutoff = body["meta"]["as_of"]
        assert (cutoff, row["peak"]["at"]) == (expected_cutoff, expected_peak)
    else:
        assert data["series"][-1] == {
            "bucket_start": "2026-03-15T16:00:00+07:00",
            "in": 1,
            "out": 0,
            "occupancy": 1,
        }
        cutoff = data["now"]
        assert isinstance(cutoff, str)
        assert cutoff == expected_cutoff

    assert datetime.fromisoformat(cutoff) == frozen_now


def test_zones_period_changes_peak_not_current(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone, is_online=True)
    for _ in range(3):
        detection_factory(zone, camera, detected_at=at(10), direction="IN")
    for _ in range(5):
        detection_factory(zone, camera, detected_at=at(10, days_ago=1), direction="IN")
        detection_factory(zone, camera, detected_at=at(17, days_ago=1), direction="OUT")

    today = viewer_client.get(ZONES, params={"period": "today"}).json()
    yesterday = viewer_client.get(ZONES, params={"period": "yesterday"}).json()
    summary = viewer_client.get(SUMMARY, params={"period": "today"}).json()

    assert today["data"][0]["current_count"] == 3
    assert yesterday["data"][0]["current_count"] == 3
    assert today["data"][0]["peak"] == {"count": 3, "at": iso_wib(at(10))}
    assert yesterday["data"][0]["peak"] == {
        "count": 5,
        "at": iso_wib(at(10, days_ago=1)),
    }
    assert today["meta"]["total_current"] == summary["data"]["current_count"] == 3
    assert sum(row["current_count"] for row in today["data"]) == 3


def test_timeseries_last_bucket_matches_summary(viewer_client, scenario):
    series = viewer_client.get(TIMESERIES).json()["data"]["series"]
    summary = viewer_client.get(SUMMARY).json()["data"]

    assert series[-1]["occupancy"] == summary["current_count"] == 12


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        ("live", (1, 1)),
        ("today", (1, 1)),
        ("yesterday", (2, 0)),
        ("last_7_days", (3, 1)),
        ("last_30_days", (4, 1)),
        ("this_month", (3, 1)),
        ("last_month", (1, 0)),
        ("custom", (3, 1)),
    ],
)
def test_period_flow_totals_agree_across_midnight(
    viewer_client,
    zone_factory,
    camera_factory,
    detection_factory,
    monkeypatch,
    period,
    expected,
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    cutoff = at(0, 16)
    monkeypatch.setattr("app.services.occupancy.now_utc", lambda: cutoff)
    for instant, direction in [
        (at(9, days_ago=20), "IN"),
        (at(23, 59, days_ago=1), "IN"),
        (at(23, 59, days_ago=1), "IN"),
        (at(0), "IN"),
        (at(0, 15), "OUT"),
        (cutoff, "IN"),
    ]:
        detection_factory(zone, camera, detected_at=instant, direction=direction)

    params = {"period": period}
    if period == "custom":
        params.update(start_date="2026-03-14", end_date="2026-03-16")
    summary = viewer_client.get(SUMMARY, params=params).json()["data"]
    zones = viewer_client.get(ZONES, params=params).json()
    timeseries = viewer_client.get(TIMESERIES, params=params).json()["data"]
    series = timeseries["series"]
    assert (summary["entries"]["count"], summary["exits"]["count"]) == expected
    assert (
        sum(bucket["in"] for bucket in series),
        sum(bucket["out"] for bucket in series),
    ) == expected
    # Two people from 23:59 stay in; one more came at 00:00 and one left at 00:15.
    assert summary["current_count"] == zones["meta"]["total_current"] == 2
    if period not in ("yesterday", "last_month"):
        assert series[-1]["occupancy"] == 2
    if period == "custom":
        assert timeseries["granularity"] == "day"
        assert series[-1]["bucket_start"] == iso_wib(at(0))


@pytest.mark.parametrize("frozen_now", [at(16, 35)], indirect=True)
@pytest.mark.parametrize(("period", "days"), [("last_7_days", 7), ("last_30_days", 30)])
def test_summary_rolling_entries_compare_adjacent_half_open_windows(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now, period, days
):
    zone = zone_factory()
    camera = camera_factory(zone)
    previous_start = at(7, 25, days_ago=2 * days - 1)
    start = at(0, days_ago=days - 1)
    for instant in (
        previous_start - timedelta(microseconds=1),  # Excluded.
        previous_start,
        start - timedelta(minutes=1),
        start - timedelta(microseconds=1),
        start,
        frozen_now,  # Excluded.
    ):
        detection_factory(zone, camera, detected_at=instant, direction="IN")

    response = viewer_client.get(SUMMARY, params={"period": period, "zone_id": zone.id})

    assert response.status_code == 200
    assert response.json()["data"]["entries"] == {
        "count": 1,
        "change_pct_vs_previous": -66.7,
    }


@pytest.mark.parametrize("frozen_now", [at(0, days_ago=14)], indirect=True)
@pytest.mark.parametrize(
    ("params", "tracks_now"),
    [
        ({"period": "last_7_days"}, True),
        (
            {"period": "custom", "start_date": "2026-02-28", "end_date": "2026-03-01"},
            True,
        ),
        ({"period": "yesterday"}, False),
        ({"period": "last_month"}, False),
        (
            {"period": "custom", "start_date": "2026-02-27", "end_date": "2026-02-28"},
            False,
        ),
    ],
    ids=["last_7_days", "open_custom", "yesterday", "last_month", "closed_custom"],
)
def test_exact_midnight_point_only_for_periods_tracking_now(
    viewer_client,
    zone_factory,
    camera_factory,
    detection_factory,
    frozen_now,
    params,
    tracks_now,
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    detection_factory(
        zone, camera, detected_at=frozen_now - timedelta(minutes=1), direction="IN"
    )
    detection_factory(zone, camera, detected_at=frozen_now, direction="IN")

    summary = viewer_client.get(SUMMARY, params=params).json()["data"]
    zones = viewer_client.get(ZONES, params=params).json()
    series = viewer_client.get(
        TIMESERIES, params={**params, "granularity": "day"}
    ).json()["data"]["series"]

    assert summary["current_count"] == zones["meta"]["total_current"] == 1
    assert summary["entries"]["count"] == sum(bucket["in"] for bucket in series) == 1
    assert summary["exits"]["count"] == sum(bucket["out"] for bucket in series) == 0
    previous_day = {
        "bucket_start": "2026-02-28T00:00:00+07:00",
        "in": 1,
        "out": 0,
        "occupancy": 1,
    }
    if tracks_now:
        assert series[-2:] == [
            previous_day,
            {"bucket_start": "2026-03-01T00:00:00+07:00", "in": 0, "out": 0, "occupancy": 1},
        ]
    else:
        assert series[-1] == previous_day


@pytest.mark.parametrize(
    ("frozen_now", "expected_now", "expected_series"),
    [
        pytest.param(
            datetime(1899, 12, 31, 17, 52, 48, 250_000, tzinfo=UTC),
            "1899-12-31T17:52:48.250000+00:00",
            [
                ("1899-12-31T16:52:48+00:00", 1, 0, 1),
                ("1899-12-31T17:52:48+00:00", 0, 1, 0),
            ],
            id="partial-hour",
        ),
        pytest.param(
            datetime(1899, 12, 31, 16, 52, 48, tzinfo=UTC),
            "1899-12-31T16:52:48+00:00",
            [("1899-12-31T16:52:48+00:00", 0, 0, 0)],
            id="midnight-reset",
        ),
    ],
    indirect=["frozen_now"],
)
def test_timeseries_uses_utc_for_historical_second_offset(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now,
    expected_now, expected_series,
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    # Jakarta midnight on 1900-01-01 was 16:52:48 UTC on the previous day.
    for timestamp, direction in [
        ("1899-12-31T17:52:47.900000+00:00", "IN"),
        ("1899-12-31T17:52:48.100000+00:00", "OUT"),
        ("1899-12-31T17:52:48.250000+00:00", "IN"),
    ]:
        detection_factory(
            zone, camera, detected_at=datetime.fromisoformat(timestamp), direction=direction
        )

    response = viewer_client.get(TIMESERIES, params={"period": "today", "granularity": "hour"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert [
        (bucket["bucket_start"], bucket["in"], bucket["out"], bucket["occupancy"])
        for bucket in data["series"]
    ] == expected_series
    assert data["now"] == expected_now


def test_historical_half_hour_offset_aligns_hourly_buckets(
    viewer_client, zone_factory, camera_factory, detection_factory, frozen_now
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    other = zone_factory(capacity=10)
    other_camera = camera_factory(other)
    for timestamp, direction in [
        ("1960-02-10T00:45:00+07:30", "OUT"),
        ("1960-02-10T01:05:00+07:30", "IN"),
        ("1960-02-10T01:59:00+07:30", "IN"),
    ]:
        detection_factory(
            zone, camera, detected_at=datetime.fromisoformat(timestamp), direction=direction
        )
    detection_factory(
        other,
        other_camera,
        detected_at=datetime.fromisoformat("1960-02-10T00:20:00+07:30"),
        direction="IN",
    )

    params = {
        "period": "custom",
        "start_date": "1960-02-10",
        "end_date": "1960-02-10",
        "zone_id": zone.id,
    }
    series = viewer_client.get(TIMESERIES, params=params).json()["data"]["series"]
    summary = viewer_client.get(SUMMARY, params=params).json()["data"]

    assert series[:2] == [
        {"bucket_start": "1960-02-10T00:00:00+07:30", "in": 0, "out": 1, "occupancy": 0},
        {"bucket_start": "1960-02-10T01:00:00+07:30", "in": 2, "out": 0, "occupancy": 2},
    ]
    assert series[-1] == {
        "bucket_start": "1960-02-10T23:00:00+07:30",
        "in": 0,
        "out": 0,
        "occupancy": 2,
    }
    assert summary["entries"]["count"] == sum(bucket["in"] for bucket in series) == 2
    assert summary["exits"]["count"] == sum(bucket["out"] for bucket in series) == 1
    assert summary["peak"] == {"count": 2, "at": "1960-02-10T01:59:00+07:30"}


@pytest.mark.parametrize(
    ("granularity", "bucket_count", "expected_flows"),
    [
        (
            "hour",
            49,
            [
                ("1963-12-31T23:00:00+07:30", 2, 0, 2),
                ("1963-12-31T23:30:00+07:00", 0, 1, 1),
                ("1964-01-01T00:00:00+07:00", 1, 1, 1),
            ],
        ),
        (
            "day",
            2,
            [
                ("1963-12-31T00:00:00+07:30", 2, 1, 1),
                ("1964-01-01T00:00:00+07:00", 1, 1, 0),
            ],
        ),
        (
            "15m",
            194,
            [
                ("1963-12-31T23:00:00+07:30", 1, 0, 1),
                ("1963-12-31T23:45:00+07:30", 1, 0, 2),
                ("1963-12-31T23:30:00+07:00", 0, 1, 1),
                ("1964-01-01T00:00:00+07:00", 1, 0, 2),
                ("1964-01-01T00:15:00+07:00", 0, 1, 1),
            ],
        ),
    ],
)
def test_historical_buckets_restart_at_midnight_after_offset_change(
    viewer_client,
    zone_factory,
    camera_factory,
    detection_factory,
    frozen_now,
    granularity,
    bucket_count,
    expected_flows,
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    # On 1963-12-31, Jakarta set its clocks back from 00:00 to 23:30.
    for timestamp, direction in [
        ("1963-12-31T23:10:00+07:30", "IN"),
        ("1963-12-31T23:45:00+07:30", "IN"),
        ("1963-12-31T23:35:00+07:00", "OUT"),
        ("1964-01-01T00:00:00+07:00", "IN"),
        ("1964-01-01T00:20:00+07:00", "OUT"),
        ("1964-01-02T00:00:00+07:00", "OUT"),
    ]:
        detection_factory(
            zone, camera, detected_at=datetime.fromisoformat(timestamp), direction=direction
        )

    params = {"period": "custom", "start_date": "1963-12-31", "end_date": "1964-01-01"}
    series = viewer_client.get(
        TIMESERIES, params={**params, "granularity": granularity}
    ).json()["data"]["series"]
    summary = viewer_client.get(SUMMARY, params=params).json()["data"]
    starts = [datetime.fromisoformat(bucket["bucket_start"]) for bucket in series]

    assert starts == sorted(set(starts))
    assert [
        (bucket["bucket_start"], bucket["in"], bucket["out"], bucket["occupancy"])
        for bucket in series
        if bucket["in"] or bucket["out"]
    ] == expected_flows
    assert len(series) == bucket_count
    assert summary["entries"]["count"] == sum(bucket["in"] for bucket in series) == 3
    assert summary["exits"]["count"] == sum(bucket["out"] for bucket in series) == 2


@pytest.fixture
def snapshot_client(engine, monkeypatch):
    def request_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, request_session)
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("path", [SUMMARY, ZONES])
def test_response_excludes_flow_committed_between_reads(
    engine, frozen_now, monkeypatch, snapshot_client, path
):
    list_zones = master.list_zones
    pending = True
    with master_rows(engine) as rows, committed_auth(engine) as auth:
        def list_zones_then_commit(session):
            nonlocal pending
            zones = list_zones(session)
            if pending:
                pending = False
                with Session(engine) as writer:
                    writer.add(
                        Detection(
                            kind="people_flow",
                            direction="IN",
                            detected_at=at(10),
                            zone_id=rows.zone_id,
                            camera_id=rows.camera_id,
                        )
                    )
                    writer.commit()
            return zones

        monkeypatch.setattr(master, "list_zones", list_zones_then_commit)
        params = {"zone_id": rows.zone_id}
        before = snapshot_client.get(path, headers=auth.headers, params=params).json()["data"]
        after = snapshot_client.get(path, headers=auth.headers, params=params).json()["data"]
        if path == SUMMARY:
            assert before["entries"]["count"] == 0
            assert after["entries"]["count"] == 1
        else:
            before, after = before[0], after[0]
        assert before["current_count"] == 0
        assert before["peak"] is None
        assert after["current_count"] == 1
        assert after["peak"] == {"count": 1, "at": iso_wib(at(10))}


def test_timeseries_uses_same_snapshot_as_zone_validation(
    engine, frozen_now, monkeypatch, snapshot_client
):
    ensure_zone = master.ensure_zone

    def ensure_zone_then_deactivate(session, zone_id):
        zone = ensure_zone(session, zone_id)
        with Session(engine) as writer:
            updated = writer.get(Zone, zone_id)
            assert updated is not None
            updated.is_active = False
            writer.commit()
        return zone

    with master_rows(engine) as rows, committed_auth(engine) as auth:
        with Session(engine) as writer:
            writer.add(
                Detection(
                    kind="people_flow",
                    direction="IN",
                    detected_at=at(10),
                    zone_id=rows.zone_id,
                    camera_id=rows.camera_id,
                )
            )
            writer.commit()

        monkeypatch.setattr(master, "ensure_zone", ensure_zone_then_deactivate)
        params = {"zone_id": rows.zone_id}
        before = snapshot_client.get(TIMESERIES, headers=auth.headers, params=params)
        assert before.status_code == 200
        series = before.json()["data"]["series"]
        assert sum(bucket["in"] for bucket in series) == 1
        assert series[-1]["occupancy"] == 1

        after = snapshot_client.get(TIMESERIES, headers=auth.headers, params=params)
        assert after.status_code == 404
        assert after.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("path", PATHS)
def test_earliest_supported_date_has_no_day_before_it(viewer_client, frozen_now, path):
    params = {"period": "custom", "start_date": "0001-01-02", "end_date": "0001-01-02"}
    assert viewer_client.get(path, params=params).status_code == 200

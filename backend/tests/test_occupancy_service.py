from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import insert

from app.core.errors import AppError
from app.core.time import iso_wib
from app.models import Detection, Floor
from app.services import occupancy, predictions
from app.services.area_map import read_area_map
from app.services.people_flow import AREA, load_peaks
from app.services.periods import Granularity

WIB = ZoneInfo("Asia/Jakarta")
DAY = date(2026, 3, 15)


def at(hour: int, minute: int = 0, *, days_ago: int = 0) -> datetime:
    day = DAY - timedelta(days=days_ago)
    return datetime.combine(day, time(hour, minute), tzinfo=WIB).astimezone(UTC)


AS_OF = at(16, 35)


def test_current_counts_carry_over_midnight_per_zone(
    session, zone_factory, camera_factory, detection_factory
):
    a = zone_factory(name="A", capacity=10, sort_order=1)
    b = zone_factory(name="B", capacity=10, sort_order=2)
    inactive = zone_factory(name="Nonaktif", capacity=99, is_active=False)
    cam_a = camera_factory(a)
    cam_b = camera_factory(b)
    cam_inactive = camera_factory(inactive)

    detection_factory(a, cam_a, detected_at=at(23, days_ago=1), direction="IN")
    detection_factory(a, cam_a, detected_at=at(1), direction="IN")
    detection_factory(a, cam_a, detected_at=at(1, 5), direction="IN")
    detection_factory(a, cam_a, detected_at=at(2), direction="OUT")
    detection_factory(b, cam_b, detected_at=at(3), direction="OUT")
    detection_factory(inactive, cam_inactive, detected_at=at(4), direction="IN")

    assert occupancy.current_counts(session, as_of=AS_OF) == {a.id: 2, b.id: 0}

    data = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    # 3 IN - 2 OUT over both active zones, although zone A shows 2.
    assert data["current_count"] == 1
    assert data["capacity"] == 20
    assert data["utilization_pct"] == 5.0


def test_entry_after_surplus_exit_counts_from_the_lowest_point(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(8), direction="IN")
    detection_factory(zone, camera, detected_at=at(8, 5), direction="IN")
    detection_factory(zone, camera, detected_at=at(9), direction="OUT")
    detection_factory(zone, camera, detected_at=at(9, 5), direction="OUT")
    detection_factory(zone, camera, detected_at=at(9, 10), direction="OUT")
    detection_factory(zone, camera, detected_at=at(10), direction="IN")

    assert occupancy.current_counts(session, as_of=AS_OF) == {zone.id: 1}
    data = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert data["peak"] == {"count": 2, "at": iso_wib(at(8, 5))}

    series = occupancy.timeseries(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity="hour",
        as_of=AS_OF,
    )["series"]
    assert series[-1] == {
        "bucket_start": iso_wib(at(16)),
        "in": 0,
        "out": 0,
        "occupancy": 1,
    }


def test_summary_period_metrics(
    session, zone_factory, camera_factory, detection_factory
):
    high = zone_factory(name="Tinggi", capacity=10, sort_order=3)
    medium = zone_factory(name="Sedang", capacity=4, sort_order=1)
    low = zone_factory(name="Rendah", capacity=10, sort_order=2)
    cam_high = camera_factory(high, code="CAM-02", is_online=True)
    camera_factory(high, code="CAM-10", is_active=False)
    cam_medium = camera_factory(medium, code="CAM-03", is_online=True)
    camera_factory(low, code="CAM-04")

    detection_factory(high, cam_high, detected_at=at(10), direction="IN")
    for _ in range(4):
        detection_factory(high, cam_high, detected_at=at(10, 1), direction="IN")
    for _ in range(4):
        detection_factory(high, cam_high, detected_at=at(10, 2), direction="IN")

    for _ in range(5):
        detection_factory(medium, cam_medium, detected_at=at(9), direction="IN")
    for _ in range(2):
        detection_factory(medium, cam_medium, detected_at=at(9, 30), direction="OUT")
    detection_factory(medium, cam_medium, detected_at=at(16, 25), direction="IN")

    for _ in range(7):
        detection_factory(high, cam_high, detected_at=at(12, days_ago=1), direction="IN")
        detection_factory(high, cam_high, detected_at=at(17, days_ago=1), direction="OUT")

    data = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )

    assert data["as_of"] == iso_wib(AS_OF)
    assert data["current_count"] == 13
    assert data["capacity"] == 24
    assert data["utilization_pct"] == 54.2
    assert data["change_15m_pct"] == 8.3
    assert data["peak"] == {"count": 13, "at": iso_wib(at(16, 25))}
    assert data["highest_zone"] == {
        "id": medium.id,
        "name": "Sedang",
        "utilization_pct": 100.0,
    }
    assert data["entries"] == {"count": 15, "change_pct_vs_previous": 114.3}
    assert data["exits"] == {"count": 2}
    assert data["zones_over_threshold"] == {
        "threshold_pct": 85,
        "count": 2,
        "total_zones": 3,
        "zones": [
            {"id": medium.id, "name": "Sedang", "utilization_pct": 100.0},
            {"id": high.id, "name": "Tinggi", "utilization_pct": 90.0},
        ],
    }
    assert data["cameras"] == {"online": 2, "total": 4}

    live = occupancy.summary(
        session,
        period="live",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert live["entries"]["change_pct_vs_previous"] is None

    scoped = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=high.id,
        as_of=AS_OF,
    )
    assert scoped["current_count"] == 9
    assert scoped["capacity"] == 10
    assert scoped["cameras"] == {"online": 1, "total": 2}
    assert scoped["zones_over_threshold"]["count"] == 1
    assert scoped["zones_over_threshold"]["total_zones"] == 1
    assert scoped["highest_zone"]["id"] == high.id


def test_summary_empty_database_fallback(session):
    data = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )

    assert data["as_of"] == iso_wib(AS_OF)
    assert data["current_count"] == 0
    assert data["capacity"] == 0
    assert data["utilization_pct"] == 0.0
    assert data["change_15m_pct"] is None
    assert data["peak"] is None
    assert data["highest_zone"] == {"id": 0, "name": "-", "utilization_pct": 0.0}
    assert data["entries"] == {"count": 0, "change_pct_vs_previous": None}
    assert data["exits"] == {"count": 0}
    assert data["zones_over_threshold"] == {
        "threshold_pct": 85,
        "count": 0,
        "total_zones": 0,
        "zones": [],
    }
    assert data["cameras"] == {"online": 0, "total": 0}


def test_peak_uses_exact_event_time_and_opening_count(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(9), direction="IN")
    detection_factory(zone, camera, detected_at=at(10), direction="IN")
    detection_factory(zone, camera, detected_at=at(13, 5), direction="OUT")

    data = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert data["current_count"] == 1
    assert data["peak"] == {"count": 2, "at": iso_wib(at(10))}

    midday = at(12)
    for by_zone, scope in ((False, AREA), (True, zone.id)):
        assert load_peaks(session, start=midday, end=AS_OF, by_zone=by_zone) == {scope: (2, midday)}

    rows, _ = occupancy._load_zone_rows(
        session,
        as_of=AS_OF,
        start=midday,
        end=AS_OF,
        zone_id=None,
        with_details=True,
    )
    assert rows[0]["peak"] == {"count": 2, "at": iso_wib(midday)}


def test_zones_shares_sort_cameras_and_meta_agree_with_summary(
    session, zone_factory, camera_factory, detection_factory
):
    a = zone_factory(name="A", capacity=10, sort_order=1)
    b = zone_factory(name="B", capacity=10, sort_order=2)
    c = zone_factory(name="C", capacity=10, sort_order=3)
    cam_a = camera_factory(a, code="CAM-02", is_online=True)
    camera_factory(a, code="CAM-10", is_active=False)
    cam_b = camera_factory(b, code="CAM-01", is_online=True)
    camera_factory(c, code="CAM-03")

    for _ in range(9):
        detection_factory(a, cam_a, detected_at=at(10), direction="IN")
    for _ in range(4):
        detection_factory(b, cam_b, detected_at=at(10), direction="IN")

    rows, meta = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    summary = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )

    assert [row["zone"]["id"] for row in rows] == [a.id, b.id, c.id]
    assert rows[0]["utilization_pct"] == 90.0
    assert rows[0]["share_of_total_pct"] == 69.2
    assert rows[0]["status"] == "critical"
    assert rows[0]["status_label"] == "Kritis"
    assert rows[1]["status"] == "safe"
    assert rows[1]["status_label"] == "Aman"
    assert rows[2]["share_of_total_pct"] == 0.0
    assert round(sum(row["share_of_total_pct"] for row in rows), 1) == 100.0
    assert [camera["code"] for camera in rows[0]["cameras"]] == ["CAM-02", "CAM-10"]
    assert [camera["status"] for camera in rows[0]["cameras"]] == ["online", "offline"]
    assert rows[0]["zone"] == {
        "id": a.id,
        "name": "A",
        "type": "parking",
        "type_label": "Parkir",
    }
    assert meta == {
        "as_of": iso_wib(AS_OF),
        "total_current": 13,
        "total_capacity": 30,
    }
    assert summary["current_count"] == meta["total_current"] == 13
    assert summary["capacity"] == meta["total_capacity"] == 30

    scoped_rows, scoped_meta = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=b.id,
        as_of=AS_OF,
    )
    assert [row["zone"]["id"] for row in scoped_rows] == [b.id]
    assert scoped_rows[0]["share_of_total_pct"] == 100.0
    assert scoped_meta["total_current"] == 4
    assert scoped_meta["total_capacity"] == 10


def test_zones_tie_break_uses_sort_order(
    session, zone_factory, camera_factory, detection_factory
):
    later = zone_factory(name="Later", capacity=10, sort_order=9)
    earlier = zone_factory(name="Earlier", capacity=10, sort_order=2)
    for zone in (later, earlier):
        camera = camera_factory(zone)
        for _ in range(5):
            detection_factory(zone, camera, detected_at=at(10), direction="IN")

    rows, _ = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert [row["zone"]["name"] for row in rows] == ["Earlier", "Later"]


def test_zone_period_changes_only_peak(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(10, days_ago=1), direction="IN")
    for _ in range(5):
        detection_factory(zone, camera, detected_at=at(10, 1, days_ago=1), direction="IN")
    for _ in range(6):
        detection_factory(zone, camera, detected_at=at(17, days_ago=1), direction="OUT")
    for _ in range(3):
        detection_factory(zone, camera, detected_at=at(9), direction="IN")

    today_rows, today_meta = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    yesterday_rows, yesterday_meta = occupancy.zones(
        session,
        period="yesterday",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )

    assert today_rows[0]["current_count"] == 3
    assert today_rows[0]["peak"] == {"count": 3, "at": iso_wib(at(9))}
    assert yesterday_rows[0]["current_count"] == 3
    assert yesterday_rows[0]["peak"] == {
        "count": 6,
        "at": iso_wib(at(10, 1, days_ago=1)),
    }
    assert today_meta["total_current"] == yesterday_meta["total_current"] == 3


def test_timeseries_dense_buckets_and_partial_now(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    for _ in range(2):
        detection_factory(zone, camera, detected_at=at(6, 10), direction="IN")
    detection_factory(zone, camera, detected_at=at(6, 20), direction="IN")
    detection_factory(zone, camera, detected_at=at(9), direction="OUT")
    detection_factory(zone, camera, detected_at=at(16, 10), direction="IN")

    data = occupancy.timeseries(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity=None,
        as_of=AS_OF,
    )
    series = data["series"]
    by_start = {item["bucket_start"]: item for item in series}

    assert data["granularity"] == "hour"
    assert data["now"] == iso_wib(AS_OF)
    assert len(series) == 17
    assert series[0]["bucket_start"] == iso_wib(at(0))
    assert series[-1]["bucket_start"] == iso_wib(at(16))
    assert by_start[iso_wib(at(6))] == {
        "bucket_start": iso_wib(at(6)),
        "in": 3,
        "out": 0,
        "occupancy": 3,
    }
    assert by_start[iso_wib(at(7))] == {
        "bucket_start": iso_wib(at(7)),
        "in": 0,
        "out": 0,
        "occupancy": 3,
    }
    assert by_start[iso_wib(at(9))] == {
        "bucket_start": iso_wib(at(9)),
        "in": 0,
        "out": 1,
        "occupancy": 2,
    }
    assert series[-1] == {
        "bucket_start": iso_wib(at(16)),
        "in": 1,
        "out": 0,
        "occupancy": 3,
    }

    summary = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert series[-1]["occupancy"] == summary["current_count"] == 3

    quarter_hour = occupancy.timeseries(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity="15m",
        as_of=AS_OF,
    )["series"]
    assert len(quarter_hour) == 67
    assert quarter_hour[-1] == {
        "bucket_start": iso_wib(at(16, 30)),
        "in": 0,
        "out": 0,
        "occupancy": 3,
    }


def test_timeseries_carries_people_across_wib_midnight(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    for _ in range(5):
        detection_factory(zone, camera, detected_at=at(23, days_ago=1), direction="IN")
    midnight = at(0)
    detection_factory(zone, camera, detected_at=midnight, direction="IN")
    detection_factory(zone, camera, detected_at=at(1, 10), direction="IN")

    at_cutoff = occupancy.timeseries(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity="hour",
        as_of=midnight,
    )
    assert at_cutoff["series"] == [
        {"bucket_start": iso_wib(midnight), "in": 0, "out": 0, "occupancy": 5}
    ]

    custom = occupancy.timeseries(
        session,
        period="custom",
        start_date=DAY - timedelta(days=1),
        end_date=DAY,
        zone_id=None,
        granularity="hour",
        as_of=AS_OF,
    )
    by_start = {item["bucket_start"]: item for item in custom["series"]}
    assert by_start[iso_wib(at(23, days_ago=1))]["occupancy"] == 5
    assert by_start[iso_wib(at(0))] == {
        "bucket_start": iso_wib(at(0)),
        "in": 1,
        "out": 0,
        "occupancy": 6,
    }
    assert by_start[iso_wib(at(1))]["occupancy"] == 7

    daily = occupancy.timeseries(
        session,
        period="last_7_days",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity="day",
        as_of=AS_OF,
    )
    by_day = {item["bucket_start"]: item for item in daily["series"]}
    assert by_day[iso_wib(at(0, days_ago=1))]["occupancy"] == 5
    assert daily["series"][-1]["occupancy"] == 7


def test_timeseries_empty_database(session):
    data = occupancy.timeseries(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        granularity=None,
        as_of=AS_OF,
    )
    assert len(data["series"]) == 17
    assert all(
        item["in"] == 0 and item["out"] == 0 and item["occupancy"] == 0
        for item in data["series"]
    )
    assert all(
        datetime.fromisoformat(item["bucket_start"]) <= AS_OF
        for item in data["series"]
    )


def test_unknown_granularity_raises_validation_error(session):
    with pytest.raises(AppError) as exc_info:
        occupancy.timeseries(
            session,
            period="today",
            start_date=None,
            end_date=None,
            zone_id=None,
            granularity=cast(Granularity, "week"),
            as_of=AS_OF,
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "VALIDATION_ERROR"
    assert exc_info.value.details is not None
    assert exc_info.value.details[0]["field"] == "granularity"


def test_empty_period_peaks_remain_distinct_from_out_only(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    out_at = at(12, days_ago=1)
    detection_factory(zone, camera, detected_at=out_at, direction="OUT")
    detection_factory(zone, camera, detected_at=at(10), direction="IN")

    for period, expected in [
        ("last_month", None),
        ("yesterday", {"count": 0, "at": iso_wib(out_at)}),
    ]:
        summary = occupancy.summary(
            session,
            period=period,
            start_date=None,
            end_date=None,
            zone_id=zone.id,
            as_of=AS_OF,
        )
        rows, _ = occupancy.zones(
            session,
            period=period,
            start_date=None,
            end_date=None,
            zone_id=zone.id,
            as_of=AS_OF,
        )
        assert summary["peak"] == rows[0]["peak"] == expected
        assert summary["current_count"] == rows[0]["current_count"] == 1


def test_trend_compares_across_midnight(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    for instant in (at(0, days_ago=1), at(23, 30, days_ago=1), at(0)):
        detection_factory(zone, camera, detected_at=instant, direction="IN")

    for minute, current, trend in [
        (0, 2, 0.0),
        (14, 3, 50.0),
        (15, 3, 50.0),
        (16, 3, 0.0),
    ]:
        data = occupancy.summary(
            session,
            period="today",
            start_date=None,
            end_date=None,
            zone_id=zone.id,
            as_of=at(0, minute),
        )
        assert data["current_count"] == current
        assert data["change_15m_pct"] == trend
    assert data["entries"] == {"count": 1, "change_pct_vs_previous": 0.0}


def test_trend_counts_the_earlier_moment_from_its_own_quietest_point(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10)
    camera = camera_factory(zone)
    for instant in (
        at(23, 30, days_ago=2), at(23, 30, days_ago=2),
        at(9, days_ago=1), at(9, days_ago=1), at(23, 40, days_ago=1),
        at(11, 5), at(11, 20),
    ):
        detection_factory(zone, camera, detected_at=instant, direction="IN")

    # 23:50 still looks back to 23:00 two days ago, 00:05 no longer does.
    for as_of, current, trend in [(at(0, 5), 3, -40.0), (at(11, 30), 3, 50.0)]:
        data = occupancy.summary(
            session, period="today", start_date=None, end_date=None, zone_id=None, as_of=as_of
        )
        assert (data["current_count"], data["change_15m_pct"]) == (current, trend)


def test_zone_status_and_display_do_not_round_into_next_band(
    session, zone_factory, camera_factory
):
    zones = {}
    for count, capacity, pct, status in [
        (96, 113, 84.9, "safe"),
        (17, 20, 85.0, "warning"),
        (188, 209, 89.9, "warning"),
        (9, 10, 90.0, "critical"),
    ]:
        zone = zone_factory(capacity=capacity)
        camera = camera_factory(zone)
        session.execute(
            insert(Detection),
            [{
                "kind": "people_flow",
                "direction": "IN",
                "detected_at": at(10),
                "zone_id": zone.id,
                "camera_id": camera.id,
            }] * count,
        )
        zones[zone.id] = (pct, status)

    rows, _ = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    summary = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert {
        row["zone"]["id"]: (row["utilization_pct"], row["status"]) for row in rows
    } == zones
    assert {
        row["id"]: row["utilization_pct"]
        for row in summary["zones_over_threshold"]["zones"]
    } == {zone_id: pct for zone_id, (pct, status) in zones.items() if status != "safe"}
    for zone_id, (pct, _) in zones.items():
        scoped = occupancy.summary(
            session,
            period="today",
            start_date=None,
            end_date=None,
            zone_id=zone_id,
            as_of=AS_OF,
        )
        assert scoped["utilization_pct"] == pct


def test_zones_rank_by_exact_utilization_even_when_display_values_tie(
    session, zone_factory, camera_factory
):
    earlier = zone_factory(capacity=99, sort_order=1)
    busier = zone_factory(capacity=209, sort_order=2)
    for zone, count in [(earlier, 89), (busier, 188)]:
        camera = camera_factory(zone)
        session.execute(
            insert(Detection),
            [{
                "kind": "people_flow",
                "direction": "IN",
                "detected_at": at(10),
                "zone_id": zone.id,
                "camera_id": camera.id,
            }] * count,
        )

    rows, _ = occupancy.zones(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    summary = occupancy.summary(
        session,
        period="today",
        start_date=None,
        end_date=None,
        zone_id=None,
        as_of=AS_OF,
    )
    assert [row["utilization_pct"] for row in rows] == [89.9, 89.9]
    assert [row["zone"]["id"] for row in rows] == [busier.id, earlier.id]
    assert summary["highest_zone"]["id"] == busier.id


def test_area_total_subtracts_exits_recorded_at_another_gate(
    session, zone_factory, camera_factory, detection_factory
):
    gate_in = zone_factory(name="Masuk", capacity=150, sort_order=1, type="entry_access")
    gate_out = zone_factory(name="Keluar", capacity=150, sort_order=2, type="exit_access")
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    for hour, minute in ((8, 0), (8, 1), (8, 2), (10, 0), (10, 1)):
        detection_factory(gate_in, cam_in, detected_at=at(hour, minute), direction="IN")
    for minute in (0, 1):
        detection_factory(gate_out, cam_out, detected_at=at(9, minute), direction="OUT")
    today = {"period": "today", "start_date": None, "end_date": None, "as_of": AS_OF}

    data = occupancy.summary(session, zone_id=None, **today)
    rows, meta = occupancy.zones(session, zone_id=None, **today)
    series = occupancy.timeseries(session, zone_id=None, granularity="hour", **today)["series"]

    # 5 IN - 2 OUT = 3. The area holds 3 at 08:02, 1 at 09:01, and 3 again at 10:01.
    assert (data["entries"]["count"], data["exits"]["count"]) == (5, 2)
    assert (data["current_count"], data["utilization_pct"]) == (3, 1.0)
    assert data["peak"] == {"count": 3, "at": iso_wib(at(8, 2))}
    assert [series[hour]["occupancy"] for hour in (7, 8, 9, 10, 16)] == [0, 3, 1, 3, 3]
    # Zone rows keep their own floor, so they can add up to more than the area total.
    assert [(row["current_count"], row["share_of_total_pct"]) for row in rows] == [
        (5, 100.0), (0, 0.0),
    ]
    assert meta["total_current"] == 3
    assert occupancy.summary(session, zone_id=gate_out.id, **today)["current_count"] == 0


def test_area_trend_and_floor_use_the_whole_area(
    session, zone_factory, camera_factory, detection_factory
):
    gate_in = zone_factory(name="Masuk", capacity=10)
    gate_out = zone_factory(name="Keluar", capacity=10)
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    today = {"period": "today", "start_date": None, "end_date": None, "zone_id": None}
    for _ in range(5):
        detection_factory(gate_in, cam_in, detected_at=at(8), direction="IN")
    # One exit before and one after 16:20, so both sides of the trend need netting.
    for hour, minute in ((9, 0), (16, 30)):
        detection_factory(gate_out, cam_out, detected_at=at(hour, minute), direction="OUT")

    # 4 people at 16:20, 3 at 16:35.
    data = occupancy.summary(session, as_of=AS_OF, **today)
    assert (data["current_count"], data["change_15m_pct"]) == (3, -25.0)

    for _ in range(5):
        detection_factory(gate_out, cam_out, detected_at=at(16, 31), direction="OUT")
    assert occupancy.summary(session, as_of=AS_OF, **today)["current_count"] == 0


def test_area_series_nets_zones_across_days(
    session, zone_factory, camera_factory, detection_factory
):
    gate_in = zone_factory(name="Masuk", capacity=10)
    gate_out = zone_factory(name="Keluar", capacity=10)
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    for _ in range(5):
        detection_factory(gate_in, cam_in, detected_at=at(8, days_ago=1), direction="IN")
    for _ in range(2):
        detection_factory(gate_out, cam_out, detected_at=at(7), direction="OUT")
    for _ in range(3):
        detection_factory(gate_in, cam_in, detected_at=at(8), direction="IN")
    custom = {
        "period": "custom", "start_date": DAY - timedelta(days=1), "end_date": DAY,
        "zone_id": None, "as_of": AS_OF,
    }

    series = occupancy.timeseries(session, granularity="day", **custom)["series"]
    # 5 stay overnight, 2 leave, 3 arrive. By 16:35 the low of 3 after 07:00 counts as empty.
    assert [(b["in"], b["out"], b["occupancy"]) for b in series] == [(5, 0, 5), (3, 2, 3)]
    data = occupancy.summary(session, **custom)
    assert data["current_count"] == 3
    assert data["peak"] == {"count": 6, "at": iso_wib(at(8))}


def test_night_shift_is_counted_by_every_endpoint(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory(capacity=10, shape=[[0, 0], [1, 0], [0, 1]])
    floor = session.get(Floor, zone.floor_id)
    floor.image_url, floor.image_width, floor.image_height = "https://example.invalid/1", 300, 200
    session.commit()
    camera = camera_factory(zone)
    for stamp, direction, count in (
        (at(22, days_ago=1), "IN", 3), (at(6), "OUT", 3), (at(7), "IN", 5),
    ):
        for _ in range(count):
            detection_factory(zone, camera, detected_at=stamp, direction=direction)

    period = {"period": "today", "start_date": None, "end_date": None, "zone_id": None}
    for as_of, expected, peak in (
        (at(0), 3, {"count": 3, "at": iso_wib(at(0))}),
        (at(3), 3, {"count": 3, "at": iso_wib(at(0))}),
        (at(6, 30), 0, {"count": 3, "at": iso_wib(at(0))}),
        (at(8), 5, {"count": 5, "at": iso_wib(at(7))}),
    ):
        summary = occupancy.summary(session, as_of=as_of, **period)
        rows, meta = occupancy.zones(session, as_of=as_of, **period)
        series = occupancy.timeseries(session, as_of=as_of, granularity=None, **period)["series"]
        floor_map = read_area_map(session, floor_id=None, as_of=as_of)
        assert [
            summary["current_count"], rows[0]["current_count"], meta["total_current"],
            series[-1]["occupancy"], floor_map["zones"][0]["current_count"],
            predictions.timeseries(session, as_of=as_of)["now"]["actual"],
            predictions.zones(session, as_of=as_of)[0]["current_count"],
        ] == [expected] * 7
        assert summary["peak"] == rows[0]["peak"] == peak


def test_deactivated_zone_takes_its_people_without_a_negative_total(
    session, zone_factory, camera_factory, detection_factory
):
    gate_in, gate_out = zone_factory(name="Masuk"), zone_factory(name="Keluar")
    cam_in, cam_out = camera_factory(gate_in), camera_factory(gate_out)
    for _ in range(5):
        detection_factory(gate_in, cam_in, detected_at=at(8), direction="IN")
    for _ in range(2):
        detection_factory(gate_out, cam_out, detected_at=at(9), direction="OUT")
    period = {"period": "today", "start_date": None, "end_date": None, "zone_id": None}
    assert occupancy.summary(session, as_of=AS_OF, **period)["current_count"] == 3

    gate_in.is_active = False
    session.commit()
    summary = occupancy.summary(session, as_of=AS_OF, **period)
    assert (summary["current_count"], summary["peak"]) == (0, {"count": 0, "at": iso_wib(at(9))})


def test_a_day_without_crossings_reads_as_empty(
    session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for _ in range(3):
        detection_factory(zone, camera, detected_at=at(8, days_ago=2), direction="IN")

    period = {"period": "today", "start_date": None, "end_date": None, "zone_id": None}
    summary = occupancy.summary(session, as_of=AS_OF, **period)
    assert (summary["current_count"], summary["change_15m_pct"], summary["peak"]) == (0, None, None)
    series = occupancy.timeseries(session, as_of=AS_OF, granularity=None, **period)["series"]
    assert [bucket["occupancy"] for bucket in series] == [0] * 17

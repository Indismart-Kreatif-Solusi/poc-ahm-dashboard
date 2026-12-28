"""HTTP contract for violations reporting against PostgreSQL."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from c6_helpers import Clock, committed_auth, master_rows
from fastapi.testclient import TestClient
from sqlalchemy import event, insert, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import get_session
from app.main import app
from app.models import Detection

WIB = ZoneInfo("Asia/Jakarta")
DAY = date(2026, 3, 15)
SUMMARY = "/api/v1/violations/summary"
TIMESERIES = "/api/v1/violations/timeseries"
BREAKDOWN = "/api/v1/violations/breakdown"
FULL_HOURS = "last_24_full_hours"


def at(hour: int, minute: int = 0, *, day: date = DAY) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=WIB).astimezone(UTC)


@pytest.fixture
def frozen_now(monkeypatch):
    clock = Clock(at(16, 35))
    monkeypatch.setattr("app.core.time.now_utc", clock)
    return clock


@pytest.fixture
def violation_factory(detection_factory):
    def make(zone, camera, detected_at, violation_type="restricted_zone"):
        return detection_factory(
            zone,
            camera,
            detected_at=detected_at,
            kind="safe_zone_violation",
            direction=None,
            violation_type=violation_type,
        )

    return make


def test_summary_exact_contract(
    viewer_client, zone_factory, camera_factory, detection_factory, violation_factory, frozen_now
):
    zone = zone_factory()
    camera = camera_factory(zone)
    yesterday = DAY - timedelta(days=1)
    for timestamp in (at(0), at(16, 34)):
        violation_factory(zone, camera, timestamp)
    violation_factory(zone, camera, at(13), "safety_line")
    for timestamp in (
        at(16, 35), at(17), at(8, day=yesterday), at(16, 34, day=yesterday),
        at(16, 35, day=yesterday), at(20, day=yesterday),
    ):
        violation_factory(zone, camera, timestamp)
    for hour in (7, 8, 9, 10):
        detection_factory(zone, camera, detected_at=at(hour))
    detection_factory(zone, camera, detected_at=at(11), direction="OUT")
    detection_factory(zone, camera, detected_at=at(16, 35))

    response = viewer_client.get(SUMMARY)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {
            "total": 3,
            "by_type": [
                {"type": "restricted_zone", "label": "Masuk zona terlarang", "count": 2},
                {"type": "safety_line", "label": "Lewat batas aman", "count": 1},
            ],
            "change_pct_vs_previous": 50.0,
            "previous_label": "kemarin",
            "top_zone": {"id": zone.id, "name": zone.name, "count": 3, "pct": 100.0},
            "top_camera": {"id": camera.id, "code": camera.code, "zone_name": zone.name, "count": 3},
            "rate_per_1000_entries": {"value": 750.0, "violations": 3, "entries": 4},
        },
    }


def test_summary_history_and_ties(
    viewer_client, session, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now,
):
    old = zone_factory(name="Zona Z")
    other = zone_factory(name="Zona A")
    current = zone_factory(name="Lokasi Sekarang")
    moved = camera_factory(old, code="CAM-Z")
    other_camera = camera_factory(other, code="CAM-A")
    violation_factory(old, moved, at(12))
    violation_factory(other, other_camera, at(11))
    detection_factory(old, moved, detected_at=at(10))
    detection_factory(other, other_camera, detected_at=at(10))
    old.name = "Zona Z (lama)"
    old.is_active = False
    moved.zone_id = current.id
    moved.is_active = False
    session.commit()

    response = viewer_client.get(SUMMARY)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 2
    assert data["top_zone"] == {"id": old.id, "name": old.name, "count": 1, "pct": 50.0}
    assert data["top_camera"] == {
        "id": moved.id, "code": moved.code, "zone_name": current.name, "count": 1,
    }

    response = viewer_client.get(SUMMARY, params={"zone_id": old.id})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    assert data["top_zone"] == {"id": old.id, "name": old.name, "count": 1, "pct": 100.0}
    assert data["top_camera"] == {
        "id": moved.id, "code": moved.code, "zone_name": old.name, "count": 1,
    }
    assert data["rate_per_1000_entries"] == {"value": 1000.0, "violations": 1, "entries": 1}

    response = viewer_client.get(SUMMARY, params={"zone_id": current.id})
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 0


def test_summary_without_denominators(
    viewer_client, zone_factory, camera_factory, detection_factory, violation_factory, frozen_now
):
    response = viewer_client.get(SUMMARY)
    assert response.status_code == 200
    assert response.json()["data"] == {
        "total": 0,
        "by_type": [
            {"type": "restricted_zone", "label": "Masuk zona terlarang", "count": 0},
            {"type": "safety_line", "label": "Lewat batas aman", "count": 0},
        ],
        "change_pct_vs_previous": None,
        "previous_label": "kemarin",
        "top_zone": None,
        "top_camera": None,
        "rate_per_1000_entries": {"value": None, "violations": 0, "entries": 0},
    }

    zone = zone_factory()
    camera = camera_factory(zone)
    violation_factory(zone, camera, at(8, day=date(2026, 3, 14)))
    detection_factory(zone, camera, detected_at=at(8))
    response = viewer_client.get(SUMMARY)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["change_pct_vs_previous"] == -100.0
    assert data["rate_per_1000_entries"] == {"value": 0.0, "violations": 0, "entries": 1}

    violation_factory(zone, camera, at(8, day=date(2026, 1, 30)))
    violation_factory(zone, camera, at(8, day=date(2026, 2, 10)))
    frozen_now.value = at(16, day=date(2026, 3, 31))
    response = viewer_client.get(SUMMARY, params={"period": "this_month"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    assert data["previous_label"] == "periode sebelumnya"
    assert data["change_pct_vs_previous"] == -50.0


def test_summary_validation_and_auth(client, viewer_client, admin_client, frozen_now):
    assert viewer_client.get(SUMMARY).status_code == 200
    assert admin_client.get(SUMMARY).status_code == 200

    response = client.get(SUMMARY, params={"period": "custom", "zone_id": 2147483647})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"

    response = viewer_client.get(SUMMARY, params={"zone_id": 2147483647})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"period": "live"}, "period"),
        ({"zone_id": 0}, "zone_id"),
        ({"zone_id": 2147483648}, "zone_id"),
        ({"zone_id": 1.5}, "zone_id"),
        ({"period": "custom", "start_date": "2026-03-12"}, "period"),
        ({"period": "custom", "end_date": "2026-03-12"}, "period"),
        ({"period": "custom", "start_date": "2025-12-15", "end_date": "2026-03-15"}, "end_date"),
        ({"period": "custom", "start_date": "2026-03-15", "end_date": "2026-03-14"}, "start_date"),
        ({"period": "custom", "start_date": "2026-03-16", "end_date": "2026-03-17"}, "start_date"),
        ({"period": "custom", "start_date": "0001-01-01", "end_date": "0001-01-02"}, "start_date"),
        ({"period": "custom", "start_date": "9999-12-30", "end_date": "9999-12-31"}, "end_date"),
        ({"start_date": "2026-02-29"}, "start_date"),
        ({"end_date": "2026-03-15T00:00:00Z"}, "end_date"),
    ],
)
def test_summary_invalid_query(viewer_client, frozen_now, params, field):
    response = viewer_client.get(SUMMARY, params=params)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


def test_summary_custom_accepts_90_inclusive_dates_and_clamps_end(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for timestamp in (
        at(23, 59, day=date(2025, 12, 15)), at(0, day=date(2025, 12, 16)),
        at(10), at(16, 35),
    ):
        violation_factory(zone, camera, timestamp)
    dates = {"start_date": "2025-12-16", "end_date": "2026-03-15"}

    response = viewer_client.get(SUMMARY, params={**dates, "period": "custom"})
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 2
    assert response.json()["data"]["change_pct_vs_previous"] == 100.0

    response = viewer_client.get(SUMMARY, params=dates)
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1


def test_summary_uses_one_snapshot(engine, monkeypatch, frozen_now):
    def request_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, request_session)
    with master_rows(engine) as rows, committed_auth(engine) as auth, TestClient(app) as client:
        def insert_violation(hour):
            with Session(engine) as writer:
                writer.add(Detection(
                    zone_id=rows.zone_id,
                    camera_id=rows.camera_id,
                    kind="safe_zone_violation",
                    violation_type="restricted_zone",
                    detected_at=at(hour),
                ))
                writer.commit()

        insert_violation(9)
        pending = True

        def commit_after_first_detection_read(_conn, _cursor, statement, *_):
            nonlocal pending
            if pending and statement.startswith("SELECT") and "FROM detections" in statement:
                pending = False
                insert_violation(10)

        event.listen(engine, "after_cursor_execute", commit_after_first_detection_read)
        try:
            before = client.get(SUMMARY, headers=auth.headers)
            after = client.get(SUMMARY, headers=auth.headers)
        finally:
            event.remove(engine, "after_cursor_execute", commit_after_first_detection_read)

        for response, count in ((before, 1), (after, 2)):
            assert response.status_code == 200
            data = response.json()["data"]
            assert data["total"] == data["top_zone"]["count"] == data["top_camera"]["count"] == count


def test_summary_and_breakdown_round_zone_share_half_even(
    viewer_client, session, zone_factory, camera_factory, frozen_now
):
    top, other = zone_factory(), zone_factory()
    top_camera, other_camera = camera_factory(top), camera_factory(other)
    for zone, camera, count in ((top, top_camera, 1063), (other, other_camera, 937)):
        row = {
            "zone_id": zone.id,
            "camera_id": camera.id,
            "kind": "safe_zone_violation",
            "violation_type": "restricted_zone",
            "detected_at": at(9),
        }
        session.execute(insert(Detection), [row] * count)
    session.commit()

    breakdown = viewer_client.get(BREAKDOWN, params={"group_by": "zone"})
    assert breakdown.status_code == 200
    assert breakdown.json()["data"]["items"][0]["pct"] == 53.2

    summary = viewer_client.get(SUMMARY)
    assert summary.status_code == 200
    assert summary.json()["data"]["top_zone"]["pct"] == 53.2


def test_breakdown_by_type_and_rounding(
    viewer_client, zone_factory, camera_factory, detection_factory, violation_factory, frozen_now
):
    zone = zone_factory()
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=at(9))
    violation_factory(zone, camera, at(16, 35))
    violation_factory(zone, camera, at(9, day=DAY - timedelta(days=1)))

    response = viewer_client.get(BREAKDOWN, params={"group_by": "type"})
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {
            "group_by": "type",
            "total": 0,
            "items": [
                {"key": "restricted_zone", "label": "Masuk zona terlarang", "count": 0, "pct": 0.0},
                {"key": "safety_line", "label": "Lewat batas aman", "count": 0, "pct": 0.0},
            ],
        },
    }

    response = viewer_client.get(BREAKDOWN, params={"group_by": "type", "period": "yesterday"})
    assert response.status_code == 200
    assert response.json()["data"] == {
        "group_by": "type",
        "total": 1,
        "items": [
            {"key": "restricted_zone", "label": "Masuk zona terlarang", "count": 1, "pct": 100.0},
            {"key": "safety_line", "label": "Lewat batas aman", "count": 0, "pct": 0.0},
        ],
    }

    violation_factory(zone, camera, at(0))
    for _ in range(15):
        violation_factory(zone, camera, at(9), "safety_line")

    response = viewer_client.get(BREAKDOWN, params={"group_by": "type"})
    assert response.status_code == 200
    assert response.json()["data"] == {
        "group_by": "type",
        "total": 16,
        "items": [
            {"key": "restricted_zone", "label": "Masuk zona terlarang", "count": 1, "pct": 6.2},
            {"key": "safety_line", "label": "Lewat batas aman", "count": 15, "pct": 93.8},
        ],
    }


def test_breakdown_zone_camera_and_history(
    viewer_client, session, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now,
):
    old = zone_factory(name="Lokasi Lama")
    second = zone_factory(name="Zona Z")
    third = zone_factory(name="Zona A")
    fourth = zone_factory()
    current = zone_factory()
    moved = camera_factory(old, code="CAM-LAMA")
    second_camera = camera_factory(fourth, code="CAM-Z")
    third_camera = camera_factory(third, code="CAM-A")
    fourth_camera = camera_factory(fourth)
    idle = camera_factory(current)
    for zone, camera, count in (
        (third, third_camera, 2),
        (second, moved, 2),
        (old, moved, 5),
        (fourth, second_camera, 2),
        (fourth, fourth_camera, 1),
    ):
        for _ in range(count):
            violation_factory(zone, camera, at(12))
    detection_factory(current, idle, detected_at=at(12))
    old.name = "Lokasi Lama (arsip)"
    old.is_active = False
    moved.zone_id = current.id
    moved.code = "CAM-PINDAH"
    moved.is_active = False
    session.commit()

    zone_response = viewer_client.get(BREAKDOWN, params={"group_by": "zone"})
    assert zone_response.status_code == 200
    assert zone_response.json()["data"] == {
        "group_by": "zone",
        "total": 12,
        "items": [
            {"key": old.id, "label": "Lokasi Lama (arsip)", "count": 5, "pct": 41.7},
            {"key": fourth.id, "label": fourth.name, "count": 3, "pct": 25.0},
            {"key": second.id, "label": "Zona Z", "count": 2, "pct": 16.7},
            {"key": third.id, "label": "Zona A", "count": 2, "pct": 16.7},
        ],
    }
    camera_response = viewer_client.get(BREAKDOWN, params={"group_by": "camera"})
    assert camera_response.status_code == 200
    assert camera_response.json()["data"] == {
        "group_by": "camera",
        "total": 12,
        "items": [
            {"key": moved.id, "label": "CAM-PINDAH", "count": 7, "pct": 58.3},
            {"key": second_camera.id, "label": "CAM-Z", "count": 2, "pct": 16.7},
            {"key": third_camera.id, "label": "CAM-A", "count": 2, "pct": 16.7},
            {"key": fourth_camera.id, "label": fourth_camera.code, "count": 1, "pct": 8.3},
        ],
    }

    params = {
        "zone_id": old.id, "period": "custom", "start_date": DAY.isoformat(),
        "end_date": DAY.isoformat(),
    }
    summary = viewer_client.get(SUMMARY, params=params)
    assert summary.status_code == 200
    assert summary.json()["data"]["total"] == 5
    for group_by, key, label in (
        ("zone", old.id, "Lokasi Lama (arsip)"),
        ("camera", moved.id, "CAM-PINDAH"),
    ):
        response = viewer_client.get(BREAKDOWN, params={**params, "group_by": group_by})
        assert response.status_code == 200
        assert response.json()["data"] == {
            "group_by": group_by,
            "total": 5,
            "items": [{"key": key, "label": label, "count": 5, "pct": 100.0}],
        }
        empty = viewer_client.get(BREAKDOWN, params={"group_by": group_by, "zone_id": current.id})
        assert empty.status_code == 200
        assert empty.json()["data"] == {"group_by": group_by, "total": 0, "items": []}
    typed = viewer_client.get(BREAKDOWN, params={**params, "group_by": "type"})
    assert typed.status_code == 200
    assert typed.json()["data"]["total"] == 5


def test_breakdown_validation(client, viewer_client, admin_client, frozen_now):
    for params in ({}, {"group_by": "floor"}):
        response = viewer_client.get(BREAKDOWN, params=params)
        assert response.status_code == 400
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["details"][0]["field"] == "group_by"

    assert admin_client.get(BREAKDOWN, params={"group_by": "type"}).status_code == 200
    params = {"group_by": "camera", "zone_id": 2147483647}
    not_found = viewer_client.get(BREAKDOWN, params=params)
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "NOT_FOUND"
    unauthorized = client.get(BREAKDOWN, params=params)
    assert unauthorized.status_code == 401
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert unauthorized.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("day", [DAY, DAY + timedelta(days=1)], ids=["sunday", "monday"])
def test_timeseries_zero_fill_and_entries(
    viewer_client, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now, day,
):
    frozen_now.value = at(3, 30, day=day)
    zone = zone_factory()
    camera = camera_factory(zone)
    for _ in range(2):
        violation_factory(zone, camera, at(0, day=day))
    violation_factory(zone, camera, at(3, 29, day=day), "safety_line")
    violation_factory(zone, camera, at(3, 30, day=day))
    detection_factory(zone, camera, detected_at=at(1, day=day))
    detection_factory(zone, camera, detected_at=at(1, 15, day=day), direction="OUT")
    detection_factory(zone, camera, detected_at=at(3, 30, day=day))

    response = viewer_client.get(TIMESERIES, params={"include_entries": "true"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["granularity"] == "hour"
    expected = [
        {
            "bucket_start": f"{day}T{hour}:00:00+07:00",
            "total": total,
            "by_type": {"restricted_zone": restricted, "safety_line": safety},
            "shift": None,
        }
        for hour, total, restricted, safety in (
            ("00", 2, 2, 0), ("01", 0, 0, 0), ("02", 0, 0, 0), ("03", 1, 0, 1)
        )
    ]
    assert data["series"] == [
        {**bucket, "entries": entries}
        for bucket, entries in zip(expected, [0, 1, 0, 0], strict=True)
    ]
    for params in ({"include_entries": "false"}, {}):
        response = viewer_client.get(TIMESERIES, params=params)
        assert response.status_code == 200
        assert response.json()["data"]["series"] == expected


@pytest.mark.parametrize(
    ("granularity", "night_start", "night_end", "first", "last", "night_count"),
    [
        ("hour", "19:00", "07:00", "19:00", "06:00", 12),
        ("15m", "19:00", "07:00", "19:00", "06:45", 48),
        ("15m", "19:15", "06:45", "19:15", "06:30", 46),
        ("hour", "19:15", "06:45", "20:00", "06:00", 11),
        ("hour", "02:00", "06:00", "02:00", "05:00", 4),
        ("day", "19:00", "07:00", None, None, 0),
    ],
)
def test_timeseries_uses_current_night_shift_for_historical_buckets(
    viewer_client, zone_factory, camera_factory, violation_factory, detection_factory,
    frozen_now, monkeypatch, granularity, night_start, night_end, first, last, night_count,
):
    day = date(2024, 1, 15)
    next_day = day + timedelta(days=1)
    zone = zone_factory()
    camera = camera_factory(zone)
    violation_factory(zone, camera, at(19, day=day))
    violation_factory(zone, camera, at(7, day=next_day), "safety_line")
    detection_factory(zone, camera, detected_at=at(20, day=day))
    params = {
        "period": "custom",
        "start_date": day.isoformat(),
        "end_date": next_day.isoformat(),
        "granularity": granularity,
        "include_entries": True,
    }
    response = viewer_client.get(TIMESERIES, params=params)
    assert response.status_code == 200
    before = response.json()["data"]
    assert all(bucket["shift"] is None for bucket in before["series"])

    monkeypatch.setenv("VIOLATIONS_NIGHT_SHIFT_START", night_start)
    monkeypatch.setenv("VIOLATIONS_NIGHT_SHIFT_END", night_end)
    schedule = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        POSTGRES_DB="unused",
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
    )
    monkeypatch.setattr("app.services.violations.settings", schedule, raising=False)
    response = viewer_client.get(TIMESERIES, params=params)
    assert response.status_code == 200
    data = response.json()["data"]
    nights = [
        bucket for bucket in data["series"] if bucket["shift"] == "shift_night"
    ]
    assert {bucket["shift"] for bucket in data["series"]} <= {None, "shift_night"}
    assert len(nights) == 2 * night_count
    if night_count:
        marked = {bucket["bucket_start"] for bucket in nights}
        for selected_day in (day, next_day):
            assert f"{selected_day}T{first}:00+07:00" in marked
            assert f"{selected_day}T{last}:00+07:00" in marked
            assert f"{selected_day}T{night_end}:00+07:00" not in marked
        assert any(bucket["total"] == 0 for bucket in nights)
    assert data["summary"] == before["summary"]
    assert [{**bucket, "shift": None} for bucket in data["series"]] == before["series"]


@pytest.mark.parametrize(
    ("day", "first_label", "second_label"),
    [
        (date(1900, 1, 1), "1899-12-31T16:00:00+00:00", "1899-12-31T17:00:00+00:00"),
        (date(1951, 1, 2), "1951-01-01T23:30:00+07:30", "1951-01-02T00:30:00+07:30"),
    ],
    ids=["subminute-offset", "minute-offset"],
)
def test_timeseries_historical_labels_preserve_fixed_grid(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now,
    monkeypatch, day, first_label, second_label,
):
    # The first grid hour starts at 23:07:12 or 23:30 Jakarta time, not at 23:00.
    monkeypatch.setenv("VIOLATIONS_NIGHT_SHIFT_START", "23:05")
    monkeypatch.setenv("VIOLATIONS_NIGHT_SHIFT_END", "00:05")
    schedule = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        POSTGRES_DB="unused",
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
    )
    monkeypatch.setattr("app.services.violations.settings", schedule, raising=False)
    zone = zone_factory()
    camera = camera_factory(zone)
    boundary = datetime.combine(day - timedelta(days=1), time(17), tzinfo=UTC)
    violation_factory(zone, camera, boundary - timedelta(seconds=1))
    violation_factory(zone, camera, boundary)
    violation_factory(zone, camera, boundary + timedelta(seconds=1), "safety_line")

    response = viewer_client.get(
        TIMESERIES,
        params={
            "period": "custom", "start_date": day.isoformat(), "end_date": day.isoformat(),
            "granularity": "hour",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["series"][:2] == [
        {
            "bucket_start": first_label,
            "total": 1,
            "by_type": {"restricted_zone": 1, "safety_line": 0},
            "shift": "shift_night",
        },
        {
            "bucket_start": second_label,
            "total": 2,
            "by_type": {"restricted_zone": 1, "safety_line": 1},
            "shift": None,
        },
    ]
    assert data["summary"]["period_total"] == 3
    assert data["summary"]["peak"] == {"bucket_start": second_label, "count": 2}


def test_timeseries_rolling_summary(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now,
):
    frozen_now.value = at(12)
    yesterday = DAY - timedelta(days=1)
    at_lower = zone_factory(name="Zona Y")
    before_lower = zone_factory(name="Zona B")
    first = zone_factory(name="Zona Z")
    second = zone_factory(name="Zona A")
    for zone, hour in ((second, 1), (first, 0)):
        camera = camera_factory(zone)
        violation_factory(zone, camera, at(hour, day=yesterday))
        violation_factory(zone, camera, at(hour, 15, day=yesterday), "safety_line")
    camera = camera_factory(at_lower)
    violation_factory(at_lower, camera, at(12, day=yesterday))
    violation_factory(at_lower, camera, at(11), "safety_line")
    camera = camera_factory(before_lower)
    violation_factory(before_lower, camera, at(12, day=yesterday) - timedelta(microseconds=1))
    violation_factory(before_lower, camera, at(12))

    response = viewer_client.get(TIMESERIES, params={"period": "yesterday"})
    assert response.status_code == 200
    assert response.json()["data"]["summary"] == {
        "last_24h_total": 2,
        "period_total": 6,
        "peak": {"bucket_start": "2026-03-14T00:00:00+07:00", "count": 2},
        "top_zones": [
            {"id": first.id, "name": first.name, "count": 2},
            {"id": second.id, "name": second.name, "count": 2},
            {"id": at_lower.id, "name": at_lower.name, "count": 1},
        ],
    }
    for zone, rolling, peak_hour in ((at_lower, 2, "12"), (before_lower, 0, "11")):
        response = viewer_client.get(TIMESERIES, params={"period": "yesterday", "zone_id": zone.id})
        assert response.status_code == 200
        assert response.json()["data"]["summary"] == {
            "last_24h_total": rolling,
            "period_total": 1,
            "peak": {"bucket_start": f"2026-03-14T{peak_hour}:00:00+07:00", "count": 1},
            "top_zones": [{"id": zone.id, "name": zone.name, "count": 1}],
        }


def test_timeseries_full_hours_and_rolling_summary_have_distinct_boundaries(
    viewer_client, session, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now,
):
    yesterday = DAY - timedelta(days=1)
    zone, current = zone_factory(), zone_factory()
    camera = camera_factory(zone)
    for detected_at, subtype in (
        (at(16, day=yesterday) - timedelta(seconds=1), "restricted_zone"),
        (at(16, day=yesterday), "restricted_zone"),
        (at(16, 35, day=yesterday), "safety_line"),
        (at(17, day=yesterday), "restricted_zone"),
        (at(16) - timedelta(seconds=1), "restricted_zone"),
        (at(16), "restricted_zone"),
        (at(16, 15), "restricted_zone"),
        (at(16, 35), "restricted_zone"),
    ):
        violation_factory(zone, camera, detected_at, subtype)
    detection_factory(zone, camera, detected_at=at(2))
    detection_factory(zone, camera, detected_at=at(2, 15), direction="OUT")
    detection_factory(zone, camera, detected_at=at(16))
    camera.zone_id = current.id
    session.commit()
    violation_factory(current, camera, at(3))

    params = {"period": FULL_HOURS, "zone_id": zone.id}
    response = viewer_client.get(TIMESERIES, params=params)
    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"granularity", "series", "summary"}
    assert data["granularity"] == "hour"
    series = data["series"]
    assert [bucket["bucket_start"] for bucket in series] == [
        *(f"2026-03-14T{hour:02d}:00:00+07:00" for hour in range(16, 24)),
        *(f"2026-03-15T{hour:02d}:00:00+07:00" for hour in range(16)),
    ]
    assert [bucket["total"] for bucket in series] == [2, 1, *([0] * 21), 1]
    assert series[0]["by_type"] == {"restricted_zone": 1, "safety_line": 1}
    assert all("entries" not in bucket for bucket in series)
    assert sum(bucket["total"] for bucket in series) == data["summary"]["period_total"] == 4
    assert data["summary"] == {
        "period_total": 4,
        "last_24h_total": 5,
        "peak": {"bucket_start": "2026-03-14T16:00:00+07:00", "count": 2},
        "top_zones": [{"id": zone.id, "name": zone.name, "count": 4}],
    }

    response = viewer_client.get(
        TIMESERIES, params={**params, "granularity": "hour", "include_entries": "true"}
    )
    assert response.status_code == 200
    assert response.json()["data"] == {
        **data,
        "series": [
            {**bucket, "entries": int(bucket["bucket_start"] == "2026-03-15T02:00:00+07:00")}
            for bucket in series
        ],
    }
    today = viewer_client.get(TIMESERIES, params={"zone_id": zone.id})
    assert today.status_code == 200
    assert today.json()["data"]["summary"]["period_total"] == 3


@pytest.mark.parametrize("positive", [False, True], ids=["zero", "tie"])
def test_timeseries_full_hours_peak_at_exact_hour(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now, positive,
):
    frozen_now.value = at(16)
    zone = zone_factory()
    camera = camera_factory(zone)
    violation_factory(zone, camera, at(16))
    if positive:
        violation_factory(zone, camera, at(16, day=DAY - timedelta(days=1)))
        violation_factory(zone, camera, at(15))

    response = viewer_client.get(TIMESERIES, params={"period": FULL_HOURS})
    assert response.status_code == 200
    data = response.json()["data"]
    series = data["series"]
    assert len(series) == 24
    assert series[0]["bucket_start"] == "2026-03-14T16:00:00+07:00"
    assert series[-1]["bucket_start"] == "2026-03-15T15:00:00+07:00"
    count = int(positive)
    assert [bucket["total"] for bucket in series] == [count, *([0] * 22), count]
    assert data["summary"] == {
        "period_total": count * 2,
        "last_24h_total": count * 2,
        "peak": {"bucket_start": "2026-03-14T16:00:00+07:00", "count": 1} if positive else None,
        "top_zones": [{"id": zone.id, "name": zone.name, "count": 2}] if positive else [],
    }


@pytest.mark.parametrize(
    ("path", "params", "field"),
    [
        (TIMESERIES, {"start_date": "2026-03-14"}, "start_date"),
        (TIMESERIES, {"end_date": "2026-03-15"}, "end_date"),
        (TIMESERIES, {"granularity": "15m"}, "granularity"),
        (TIMESERIES, {"granularity": "day"}, "granularity"),
        (SUMMARY, {}, "period"),
        (BREAKDOWN, {"group_by": "type"}, "period"),
    ],
)
def test_timeseries_full_hours_parameter_validation(viewer_client, frozen_now, path, params, field):
    response = viewer_client.get(path, params={**params, "period": FULL_HOURS})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize(
    ("end_date", "granularity", "expected_granularity", "bucket_count", "hit_indices"),
    [
        ("2026-03-13", None, "hour", 48, (0, 23, 24)),
        ("2026-03-14", None, "day", 3, (0, 0, 1)),
        ("2026-03-14", "15m", "15m", 288, (0, 95, 96)),
        ("2026-03-13", "day", "day", 2, (0, 0, 1)),
    ],
)
def test_timeseries_calendar_and_empty(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now,
    end_date, granularity, expected_granularity, bucket_count, hit_indices,
):
    first = date(2026, 3, 12)
    second = date(2026, 3, 13)
    zone = zone_factory()
    camera = camera_factory(zone)
    for timestamp in (
        at(0, day=first) - timedelta(microseconds=1),
        at(0, day=first),
        at(0, day=second) - timedelta(microseconds=1),
        at(0, day=second),
        at(0, day=date.fromisoformat(end_date) + timedelta(days=1)),
    ):
        violation_factory(zone, camera, timestamp)

    params = {"period": "custom", "start_date": first.isoformat(), "end_date": end_date}
    if granularity is not None:
        params["granularity"] = granularity
    response = viewer_client.get(TIMESERIES, params=params)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["granularity"] == expected_granularity
    assert data["series"][0]["bucket_start"] == "2026-03-12T00:00:00+07:00"
    assert [bucket["total"] for bucket in data["series"]] == [
        hit_indices.count(i) for i in range(bucket_count)
    ]
    assert data["summary"]["period_total"] == 3


def test_timeseries_at_wib_midnight(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now,
):
    frozen_now.value = at(0)
    zone = zone_factory()
    camera = camera_factory(zone)
    violation_factory(zone, camera, at(0) - timedelta(microseconds=1))
    violation_factory(zone, camera, at(0))

    response = viewer_client.get(TIMESERIES)
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {
            "granularity": "hour",
            "series": [],
            "summary": {"last_24h_total": 1, "period_total": 0, "peak": None, "top_zones": []},
        },
    }


def test_timeseries_historical_90_dates_at_15_minutes(
    viewer_client, zone_factory, camera_factory, violation_factory, frozen_now,
):
    start = date(2026, 1, 1)
    end = date(2026, 4, 1)
    frozen_now.value = at(16, day=end)
    zone = zone_factory()
    camera = camera_factory(zone)
    violation_factory(zone, camera, at(0, day=start) - timedelta(microseconds=1))
    violation_factory(zone, camera, at(0, day=start))
    violation_factory(zone, camera, at(0, day=end) - timedelta(microseconds=1), "safety_line")
    violation_factory(zone, camera, at(0, day=end))

    response = viewer_client.get(
        TIMESERIES,
        params={
            "period": "custom", "start_date": "2026-01-01", "end_date": "2026-03-31",
            "granularity": "15m",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["granularity"] == "15m"
    midnight = datetime(2026, 1, 1)
    assert [bucket["bucket_start"] for bucket in data["series"]] == [
        f"{midnight + timedelta(minutes=15 * i):%Y-%m-%dT%H:%M:%S}+07:00"
        for i in range(8640)
    ]
    assert data["series"][0]["by_type"] == {"restricted_zone": 1, "safety_line": 0}
    assert data["series"][-1]["by_type"] == {"restricted_zone": 0, "safety_line": 1}
    assert all(bucket["shift"] is None for bucket in data["series"])
    assert data["summary"]["period_total"] == 2


def test_violation_totals_agree_across_endpoints(
    viewer_client, session, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now,
):
    old = zone_factory()
    current = zone_factory()
    moved = camera_factory(old)
    other = camera_factory(current)
    violation_factory(old, moved, at(0))
    violation_factory(old, moved, at(16, 34), "safety_line")
    violation_factory(current, other, at(5))
    violation_factory(old, moved, at(16, 35))
    for zone, camera, hour in ((old, moved, 7), (old, moved, 8), (current, other, 9)):
        detection_factory(zone, camera, detected_at=at(hour))
    detection_factory(old, moved, detected_at=at(9), direction="OUT")
    detection_factory(old, moved, detected_at=at(16, 35))
    old.is_active = False
    moved.zone_id = current.id
    moved.is_active = False
    session.commit()

    for scope, total, entries in (({}, 3, 3), ({"zone_id": old.id}, 2, 2)):
        params = {
            **scope, "period": "custom", "start_date": "2026-03-15", "end_date": "2026-03-16",
        }
        summary = viewer_client.get(SUMMARY, params=params)
        timeseries = viewer_client.get(TIMESERIES, params={**params, "include_entries": "true"})
        breakdown = viewer_client.get(BREAKDOWN, params={**params, "group_by": "type"})
        assert (summary.status_code, timeseries.status_code, breakdown.status_code) == (200, 200, 200)
        v1, v2, v3 = (response.json()["data"] for response in (summary, timeseries, breakdown))
        assert v1["total"] == v2["summary"]["period_total"] == v3["total"] == total
        assert sum(bucket["total"] for bucket in v2["series"]) == total
        assert v1["rate_per_1000_entries"]["entries"] == sum(
            bucket["entries"] for bucket in v2["series"]
        ) == entries
        assert v2["series"][-1]["bucket_start"] == "2026-03-15T16:00:00+07:00"


def test_timeseries_validation(client, viewer_client, admin_client, frozen_now):
    for params, field in (
        ({"granularity": "minute"}, "granularity"),
        ({"include_entries": "maybe"}, "include_entries"),
        ({"period": "custom", "start_date": "2025-12-15", "end_date": "2026-03-15"}, "end_date"),
    ):
        response = viewer_client.get(TIMESERIES, params=params)
        assert response.status_code == 400
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["details"][0]["field"] == field
    unauthorized = client.get(TIMESERIES)
    assert unauthorized.status_code == 401
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert unauthorized.json()["error"]["code"] == "UNAUTHORIZED"
    assert admin_client.get(TIMESERIES).status_code == 200
    response = viewer_client.get(TIMESERIES, params={"zone_id": 2147483647})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("include_entries", [False, True])
def test_timeseries_preserves_buckets_across_db_dst_fold(
    viewer_client, session, zone_factory, camera_factory, detection_factory, violation_factory,
    frozen_now, include_entries,
):
    day = date(2025, 11, 2)
    zone = zone_factory()
    camera = camera_factory(zone)
    # Noon and 13:00 WIB both land in the repeated 01:00 hour in New York.
    violation_factory(zone, camera, at(12, day=day))
    violation_factory(zone, camera, at(13, day=day))
    violation_factory(zone, camera, at(13, 15, day=day), "safety_line")
    detection_factory(zone, camera, detected_at=at(12, 30, day=day))
    session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))

    response = viewer_client.get(
        TIMESERIES,
        params={
            "period": "custom", "start_date": "2025-11-02", "end_date": "2025-11-02",
            "granularity": "hour", "include_entries": include_entries,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    expected = [
        {
            "bucket_start": "2025-11-02T12:00:00+07:00", "total": 1,
            "by_type": {"restricted_zone": 1, "safety_line": 0}, "shift": None,
        },
        {
            "bucket_start": "2025-11-02T13:00:00+07:00", "total": 2,
            "by_type": {"restricted_zone": 1, "safety_line": 1}, "shift": None,
        },
    ]
    if include_entries:
        expected[0]["entries"] = 1
        expected[1]["entries"] = 0
    assert data["series"][12:14] == expected
    assert data["summary"]["period_total"] == 3


def test_timeseries_rejects_daily_bucket_calendar_underflow(authed_client_factory, frozen_now):
    viewer = authed_client_factory("viewer", raise_server_exceptions=False)
    response = viewer.get(
        TIMESERIES,
        params={
            "period": "custom", "start_date": "0001-01-02", "end_date": "0001-01-02",
            "granularity": "day",
        },
    )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "start_date"

from datetime import UTC, datetime

import pytest
from c6_helpers import committed_auth, master_rows
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.database import get_session
from app.main import app
from app.services import camera_events

PATH = "/api/v1/cameras/event-counts"
DAY = {"period": "custom", "start_date": "2026-01-01", "end_date": "2026-01-01"}


def test_viewer_event_counts_keep_order_status_and_inclusive_wib_dates(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    offline = camera_factory(zone, code="CAM-100")
    counted = camera_factory(zone, code="CAM-03", is_online=True)
    empty = camera_factory(zone, code="CAM-10", is_online=True)
    inactive = camera_factory(zone, code="CAM-21", is_online=True, is_active=False)
    offline_empty = camera_factory(zone, code="CAM-20")
    start = datetime(2025, 12, 31, 17, tzinfo=UTC)
    next_day = datetime(2026, 1, 1, 17, tzinfo=UTC)
    detection_factory(zone, counted, detected_at=start)
    detection_factory(zone, counted, detected_at=start)
    detection_factory(
        zone,
        counted,
        detected_at=datetime(2026, 1, 1, 16, 59, 59, 999999, tzinfo=UTC),
        kind="safe_zone_violation",
        direction=None,
        violation_type="restricted_zone",
    )
    detection_factory(
        zone, counted, detected_at=datetime(2025, 12, 31, 16, 59, 59, 999999, tzinfo=UTC)
    )
    detection_factory(zone, counted, detected_at=next_day)
    detection_factory(zone, offline, detected_at=start)
    detection_factory(zone, inactive, detected_at=start)

    response = viewer_client.get(PATH, params=DAY)

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [
            {
                "camera": {
                    "id": camera.id,
                    "code": camera.code,
                    "name": camera.name,
                    "status": status,
                },
                "zone": {"id": zone.id, "name": zone.name},
                "event_count": count,
            }
            for camera, status, count in (
                (counted, "online", 3),
                (empty, "online", 0),
                (offline_empty, "offline", None),
                (inactive, "offline", 1),
                (offline, "offline", 1),
            )
        ],
    }


def test_event_counts_preserve_named_periods_and_default(
    viewer_client, zone_factory, camera_factory, detection_factory, monkeypatch
):
    monkeypatch.setattr(
        "app.services.camera_events.now_utc", lambda: datetime(2026, 4, 10, 4, tzinfo=UTC)
    )
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    for timestamp in (
        "2026-02-28T16:59:59+00:00",
        "2026-02-28T17:00:00+00:00",
        "2026-03-11T16:59:59+00:00",
        "2026-03-11T17:00:00+00:00",
        "2026-03-31T16:59:59+00:00",
        "2026-03-31T17:00:00+00:00",
        "2026-04-03T16:59:59+00:00",
        "2026-04-03T17:00:00+00:00",
        "2026-04-08T17:00:00+00:00",
        "2026-04-09T16:59:59+00:00",
        "2026-04-09T17:00:00+00:00",
        "2026-04-10T04:00:00+00:00",
        "2026-04-10T04:00:01+00:00",
    ):
        detection_factory(zone, camera, detected_at=datetime.fromisoformat(timestamp))

    for params, expected in (
        ({}, 1),
        ({"period": "live"}, 1),
        ({"period": "today"}, 1),
        ({"period": "yesterday"}, 2),
        ({"period": "last_7_days"}, 4),
        ({"period": "last_30_days"}, 8),
        ({"period": "this_month"}, 6),
        ({"period": "last_month"}, 4),
    ):
        response = viewer_client.get(PATH, params=params)
        assert response.status_code == 200, params
        assert response.json()["data"][0]["event_count"] == expected, params


def test_event_counts_accept_exactly_90_calendar_days(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, is_online=True)
    detection_factory(zone, camera, detected_at=datetime(2026, 3, 31, 16, 59, tzinfo=UTC))

    response = viewer_client.get(PATH, params={**DAY, "end_date": "2026-03-31"})

    assert response.status_code == 200
    assert response.json()["data"][0]["event_count"] == 1


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({**DAY, "end_date": "2026-04-01"}, "end_date"),  # 91 days
        ({"period": "custom"}, "period"),
        ({"period": "custom", "start_date": DAY["start_date"]}, "period"),
        ({"period": "custom", "end_date": DAY["end_date"]}, "period"),
        ({**DAY, "end_date": "2025-12-31"}, "start_date"),
        ({**DAY, "end_date": "2026-02-30"}, "end_date"),
        ({**DAY, "start_date": "0001-01-01", "end_date": "0001-01-02"}, "start_date"),
        ({**DAY, "start_date": "9999-12-30", "end_date": "9999-12-31"}, "end_date"),
        ({"period": "arbitrary"}, "period"),
        ({"zone_id": 0}, "zone_id"),
        ({"zone_id": 2147483648}, "zone_id"),
    ],
)
def test_event_counts_reject_invalid_queries(viewer_client, params, field):
    response = viewer_client.get(PATH, params=params)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize("field", ["start_date", "end_date"])
@pytest.mark.parametrize("value", ["2026-01-01T00:00:00Z", "20260101"])
def test_event_counts_reject_noncanonical_dates(viewer_client, monkeypatch, field, value):
    monkeypatch.setattr(
        "app.services.camera_events.now_utc", lambda: datetime(2026, 1, 2, tzinfo=UTC)
    )
    response = viewer_client.get(PATH, params={**DAY, field: value})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


def test_event_counts_reject_future_only_custom_window(viewer_client, monkeypatch):
    monkeypatch.setattr(
        "app.services.camera_events.now_utc",
        lambda: datetime(2025, 12, 31, 16, 59, 59, tzinfo=UTC),
    )
    response = viewer_client.get(PATH, params=DAY)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "start_date"


def test_event_counts_zone_filter_uses_camera_and_detection_zones_after_move(
    admin_client, viewer_client, zone_factory, camera_factory, detection_factory
):
    old_zone = zone_factory()
    new_zone = zone_factory()
    camera = camera_factory(old_zone, is_online=True)
    empty = camera_factory(old_zone, is_online=True)
    detection_factory(old_zone, camera)

    moved = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json={"name": camera.name, "stream_url": camera.stream_url, "zone_id": new_zone.id},
    )
    assert moved.status_code == 200
    detection_factory(new_zone, camera)

    for params, expected in (
        (DAY, [(camera.id, new_zone, 2), (empty.id, old_zone, 0)]),
        (
            {**DAY, "zone_id": old_zone.id},
            [(camera.id, old_zone, 1), (empty.id, old_zone, 0)],
        ),
        ({**DAY, "zone_id": new_zone.id}, [(camera.id, new_zone, 1)]),
        (
            {
                **DAY,
                "start_date": "2025-12-31",
                "end_date": "2025-12-31",
                "zone_id": old_zone.id,
            },
            [(empty.id, old_zone, 0)],
        ),
    ):
        response = viewer_client.get(PATH, params=params)
        assert response.status_code == 200
        assert [
            (row["camera"]["id"], row["zone"], row["event_count"])
            for row in response.json()["data"]
        ] == [
            (camera_id, {"id": zone.id, "name": zone.name}, count)
            for camera_id, zone, count in expected
        ]


def test_event_counts_unknown_zone_is_404(viewer_client):
    response = viewer_client.get(PATH, params={**DAY, "zone_id": 999999})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_event_counts_validates_filter_and_reads_counts_in_one_snapshot(engine, monkeypatch):
    def read_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, read_session)
    count = camera_events.camera_event_counts
    with master_rows(engine) as master, committed_auth(engine) as auth, TestClient(app) as client:
        params = {**DAY, "zone_id": master.zone_id}
        initial = client.get(PATH, params=params, headers=auth.headers)
        assert initial.status_code == 200

        def deactivate_after_validation(session, **kwargs):
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    "UPDATE zones SET name = 'C6 concurrent edit', is_active = false WHERE id = %s",
                    (master.zone_id,),
                )
            return count(session, **kwargs)

        monkeypatch.setattr(camera_events, "camera_event_counts", deactivate_after_validation)
        concurrent = client.get(PATH, params=params, headers=auth.headers)
        assert concurrent.status_code == 200
        assert concurrent.json() == initial.json()

        after = client.get(PATH, params=params, headers=auth.headers)
        assert after.status_code == 404
        assert after.json()["error"]["code"] == "NOT_FOUND"

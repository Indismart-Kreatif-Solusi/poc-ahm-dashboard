"""HTTP contract for detection history against PostgreSQL."""

from datetime import UTC, datetime, timedelta

import pytest
from c6_helpers import committed_auth, master_rows
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.database import get_session
from app.main import app
from app.models import Detection

_PATH = "/api/v1/detections"
_AS_OF = datetime.fromisoformat("2026-11-16T16:35:02.123457+07:00")
_EVENT_TIME = datetime.fromisoformat("2026-11-16T09:00:00+07:00")


@pytest.fixture(autouse=True)
def _freeze_time(monkeypatch):
    monkeypatch.setattr("app.core.time.now_utc", lambda: _AS_OF)


def _history(client, **params):
    response = client.get(_PATH, params=params)
    assert response.status_code == 200, response.json()
    payload = response.json()
    assert payload["success"] is True
    return payload["data"], payload["meta"]


def _ids(client, **params):
    return [row["id"] for row in _history(client, **params)[0]]


def test_d1_uses_wib_dates_and_excludes_the_request_cutoff(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    yesterday = detection_factory(
        zone, camera, detected_at=datetime.fromisoformat("2026-11-15T23:59:59.999999+07:00")
    )
    midnight = detection_factory(
        zone, camera, detected_at=datetime.fromisoformat("2026-11-16T00:00:00+07:00")
    )
    before_cutoff = detection_factory(zone, camera, detected_at=_AS_OF - timedelta(microseconds=1))
    detection_factory(zone, camera, detected_at=_AS_OF)
    detection_factory(zone, camera, detected_at=_AS_OF + timedelta(microseconds=1))

    data, meta = _history(viewer_client)
    assert [(row["id"], row["detected_at"]) for row in data] == [
        (before_cutoff.id, "2026-11-16T16:35:02.123456+07:00"),
        (midnight.id, "2026-11-16T00:00:00+07:00"),
    ]
    assert meta == {"page": 1, "per_page": 10, "total": 2, "total_pages": 1}
    assert _ids(viewer_client, start_date="2026-11-15", end_date="2026-11-15") == [yesterday.id]
    assert _ids(viewer_client, start_date="2026-08-20", end_date="2026-11-17") == [
        before_cutoff.id, midnight.id, yesterday.id,
    ]


def test_d1_without_dates_lists_the_latest_day_with_a_match(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone, name="Kamera Ramp")
    other = camera_factory(zone, name="Kamera Blok")

    def violation(at, on=camera):
        return detection_factory(
            zone, on, detected_at=datetime.fromisoformat(at), kind="safe_zone_violation",
            direction=None, violation_type="restricted_zone",
        ).id

    violation("2026-11-13T23:59:59.999999+07:00")
    first = violation("2026-11-14T00:00:00+07:00")
    last = violation("2026-11-14T23:59:59.999999+07:00")
    newer_elsewhere = violation("2026-11-15T10:00:00+07:00", other)
    flow = detection_factory(zone, camera, detected_at=_EVENT_TIME).id
    violation("2026-11-16T16:35:02.123457+07:00")
    params = {"type": "safe_zone_violation"}

    assert _ids(viewer_client) == [flow]
    assert _ids(viewer_client, **params) == [newer_elsewhere]
    for match in ({"camera_id": camera.id}, {"q": "ramp"}):
        data, meta = _history(viewer_client, **params, **match, per_page=1)
        assert [row["id"] for row in data] == [last]
        assert meta == {"page": 1, "per_page": 1, "total": 2, "total_pages": 2}
        assert _ids(viewer_client, **params, **match, sort="detected_at") == [first, last]
    today = {"start_date": "2026-11-16", "end_date": "2026-11-16"}
    assert _ids(viewer_client, **params, **today) == []


def test_d1_cursor_without_dates_stays_on_the_day_it_started(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    detection_factory(zone, camera, detected_at=_EVENT_TIME - timedelta(days=3))
    older = detection_factory(zone, camera, detected_at=_EVENT_TIME - timedelta(days=2))
    newer = detection_factory(zone, camera, detected_at=older.detected_at + timedelta(hours=1))
    params = {"pagination": "cursor", "per_page": 1}
    data, meta = _history(viewer_client, **params)
    assert [row["id"] for row in data] == [newer.id]

    # A late row for today must not move a walk that is already under way.
    detection_factory(zone, camera, detected_at=_EVENT_TIME)
    data, meta = _history(viewer_client, **params, cursor=meta["next_cursor"])
    assert [row["id"] for row in data] == [older.id]
    assert meta["next_cursor"] is None


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"start_date": "2026-11-16"}, "end_date"),
        ({"end_date": "2026-11-16"}, "start_date"),
        ({"start_date": "20261116", "end_date": "2026-11-16"}, "start_date"),
        ({"start_date": "2026-11-16", "end_date": "2026-11-15"}, "start_date"),
        ({"start_date": "2026-08-18", "end_date": "2026-11-16"}, "end_date"),
        ({"start_date": "2026-11-17", "end_date": "2026-11-17"}, "start_date"),
        ({"start_date": "0001-01-01", "end_date": "0001-01-01"}, "start_date"),
        ({"start_date": "9999-12-31", "end_date": "9999-12-31"}, "end_date"),
        ({"zone_id": 0}, "zone_id"),
        ({"camera_id": 2_147_483_648}, "camera_id"),
        ({"type": "invalid"}, "type"),
        ({"direction": "in"}, "direction"),
        ({"has_snapshot": "maybe"}, "has_snapshot"),
        ({"sort": "id"}, "sort"),
        ({"page": 0}, "page"),
        ({"per_page": 101}, "per_page"),
        ({"q": "x" * 101}, "q"),
        ({"q": "camera\0name"}, "q"),
        ({"period": "today"}, "period"),
    ],
)
def test_d1_rejects_invalid_filters_with_contract_error(viewer_client, params, field):
    response = viewer_client.get(_PATH, params=params)
    assert response.status_code == 400, response.json()
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {detail["field"] for detail in error["details"]} == {field}


def test_d1_filters_by_recorded_zone_and_searches_literal_names_and_event_codes(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    original = zone_factory(name="Ramp Masuk", type="entry_access", is_active=False)
    current = zone_factory()
    camera = camera_factory(current, name="CAM%_ Barat", is_active=False)
    flow = detection_factory(original, camera, detected_at=_EVENT_TIME, direction="OUT")
    violation = detection_factory(
        original, camera, detected_at=_EVENT_TIME, kind="safe_zone_violation",
        direction=None, violation_type="safety_line",
    )
    overflow_id = "9223372036854775808"
    other_camera = camera_factory(current, name=f"CamXX Barat {overflow_id}")
    other = detection_factory(current, other_camera, detected_at=_EVENT_TIME)

    data, _ = _history(viewer_client, zone_id=original.id, camera_id=camera.id)
    assert [row["id"] for row in data] == [violation.id, flow.id]
    assert data[-1] == {
        "id": flow.id, "event_code": f"CE-{flow.id}",
        "detected_at": "2026-11-16T09:00:00+07:00", "type": "people_flow",
        "type_label": "Arus orang", "violation_type": None, "direction": "OUT",
        "zone": {"id": original.id, "name": "Ramp Masuk", "type": "entry_access", "type_label": "Akses masuk"},
        "camera": {"id": camera.id, "code": camera.code, "name": "CAM%_ Barat"},
        "snapshot_url": None, "thumbnail_url": None,
    }
    assert _ids(viewer_client, sort="detected_at") == [flow.id, violation.id, other.id]
    assert _ids(viewer_client, zone_id=current.id) == [other.id]
    assert _ids(viewer_client, camera_id=camera.id, q=f" {flow.id} ") == [flow.id]
    assert _ids(viewer_client, q=f"cE-{flow.id}") == [flow.id]
    assert _ids(viewer_client, q=f"sZ-{violation.id}") == [violation.id]
    assert _ids(viewer_client, q=f"CE-{violation.id}") == []
    assert _ids(viewer_client, q=overflow_id) == [other.id]
    assert _ids(viewer_client, q="cam%_") == [violation.id, flow.id]
    assert _ids(viewer_client, type="people_flow", direction="OUT", q="cam") == [flow.id]
    assert _history(viewer_client, type="safe_zone_violation", direction="IN") == (
        [], {"page": 1, "per_page": 10, "total": 0, "total_pages": 0},
    )
    for field in ("zone_id", "camera_id"):
        response = viewer_client.get(_PATH, params={field: 2_147_483_647})
        assert response.status_code == 404, response.json()
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_d1_public_media_and_pagination_match_list_and_grid_consumers(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    rows = [
        detection_factory(
            zone, camera, detected_at=_EVENT_TIME + timedelta(minutes=i),
            kind="safe_zone_violation", direction=None, violation_type="restricted_zone",
            snapshot_key=f"event-{i}.jpg" if i >= 7 else None,
            thumbnail_key=f"thumb-{i}.jpg" if i % 2 else None,
        ) for i in range(19)
    ]
    newest = [row.id for row in reversed(rows)]
    params = {"type": "safe_zone_violation"}
    assert _ids(viewer_client, **params, per_page=1) == newest[:1]
    data, meta = _history(viewer_client, **params, per_page=5, page=2)
    assert [row["id"] for row in data] == newest[5:10]
    assert meta == {"page": 2, "per_page": 5, "total": 19, "total_pages": 4}
    assert _history(viewer_client, **params, per_page=100, page=2_147_483_647) == (
        [], {"page": 2_147_483_647, "per_page": 100, "total": 19, "total_pages": 1},
    )

    data, meta = _history(viewer_client, **params, per_page=12, has_snapshot="true")
    assert [row["id"] for row in data] == newest[:12]
    assert meta == {"page": 1, "per_page": 12, "total": 12, "total_pages": 1}
    prefix = "https://media.example.test/snapshots"
    assert data[0]["event_code"] == f"SZ-{rows[-1].id}"
    assert data[0]["type_label"] == "Pelanggaran safe zone"
    assert data[0]["violation_type"] == "restricted_zone"
    assert data[0]["direction"] is None
    assert data[0]["snapshot_url"] == f"{prefix}/event-18.jpg"
    assert data[0]["thumbnail_url"] is None
    assert data[1]["thumbnail_url"] == f"{prefix}/thumb-17.jpg"

    data, meta = _history(viewer_client, **params, has_snapshot="false")
    assert [row["id"] for row in data] == newest[12:]
    assert meta["total"] == 7
    assert all(row["snapshot_url"] is None for row in data)
    assert data[1]["thumbnail_url"] == f"{prefix}/thumb-5.jpg"


@pytest.mark.parametrize("sort", ["detected_at", "-detected_at"])
def test_d1_cursor_keeps_order_through_timestamp_ties(
    viewer_client, zone_factory, camera_factory, detection_factory, sort
):
    zone = zone_factory()
    camera = camera_factory(zone)
    tie = _EVENT_TIME.replace(microsecond=123456)
    tied_ids = [detection_factory(zone, camera, detected_at=tie).id for _ in range(4)]
    earlier = detection_factory(zone, camera, detected_at=tie - timedelta(microseconds=1))
    later = detection_factory(zone, camera, detected_at=tie + timedelta(microseconds=1))
    expected = [earlier.id, *tied_ids, later.id]
    if sort == "-detected_at":
        expected.reverse()

    cursor = {}
    for i in range(0, len(expected), 2):
        data, meta = _history(
            viewer_client, pagination="cursor", per_page=2, sort=sort, **cursor
        )
        assert [row["id"] for row in data] == expected[i:i + 2]
        assert set(meta) == {"per_page", "next_cursor"} and meta["per_page"] == 2
        if i + 2 < len(expected):
            assert isinstance(meta["next_cursor"], str) and meta["next_cursor"]
            cursor = {"cursor": meta["next_cursor"]}
        else:
            assert meta["next_cursor"] is None


@pytest.mark.parametrize("sort", ["detected_at", "-detected_at"])
def test_d1_cursor_preserves_instants_with_historical_subminute_offset(
    viewer_client, zone_factory, camera_factory, detection_factory, session, sort
):
    session.connection().exec_driver_sql("SET LOCAL TIME ZONE 'Africa/Monrovia'")
    zone = zone_factory()
    camera = camera_factory(zone)
    instant = datetime(1960, 6, 1, 12, 0, 0, 123456, tzinfo=UTC)
    earlier = detection_factory(zone, camera, detected_at=instant)
    later = detection_factory(zone, camera, detected_at=instant + timedelta(seconds=10))
    assert earlier.detected_at.utcoffset() == timedelta(minutes=-44, seconds=-30)
    first, second = (earlier, later) if sort == "detected_at" else (later, earlier)
    params = {
        "pagination": "cursor", "per_page": 1, "sort": sort,
        "start_date": "1960-06-01", "end_date": "1960-06-01",
    }

    data, meta = _history(viewer_client, **params)
    assert [row["id"] for row in data] == [first.id]
    cursor = meta["next_cursor"]
    assert cursor is not None

    data, meta = _history(viewer_client, **params, cursor=cursor)
    assert [row["id"] for row in data] == [second.id]
    assert meta["next_cursor"] is None


def test_d1_cursor_preserves_wib_day_and_exclusive_cutoff(
    viewer_client, zone_factory, camera_factory, detection_factory, monkeypatch
):
    zone = zone_factory()
    camera = camera_factory(zone)
    cutoff = _AS_OF.replace(hour=23, minute=59, second=59, microsecond=999998)
    first = detection_factory(zone, camera, detected_at=_EVENT_TIME)
    last = detection_factory(zone, camera, detected_at=cutoff - timedelta(microseconds=1))
    detection_factory(zone, camera, detected_at=cutoff)
    detection_factory(zone, camera, detected_at=cutoff + timedelta(microseconds=2))
    monkeypatch.setattr("app.core.time.now_utc", lambda: cutoff)
    params = {"pagination": "cursor", "sort": "detected_at"}
    data, meta = _history(viewer_client, **params, per_page=1)
    assert [row["id"] for row in data] == [first.id]

    monkeypatch.setattr("app.core.time.now_utc", lambda: cutoff + timedelta(seconds=1))
    data, meta = _history(viewer_client, **params, per_page=2, cursor=meta["next_cursor"])
    assert [row["id"] for row in data] == [last.id]
    assert meta == {"per_page": 2, "next_cursor": None}


def test_d1_cursor_rejects_changed_query_and_requires_opt_in(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    for _ in range(2):
        detection_factory(zone, camera, detected_at=_EVENT_TIME)
    _, meta = _history(viewer_client, pagination="cursor", per_page=1)
    cursor = meta["next_cursor"]
    for params, field in [
        ({"cursor": cursor}, "cursor"),
        ({"pagination": "cursor", "page": 1}, "page"),
        ({"pagination": "cursor", "cursor": cursor, "has_snapshot": "false"}, "cursor"),
        ({"pagination": "cursor", "cursor": cursor, "sort": "detected_at"}, "cursor"),
        ({"pagination": "cursor", "cursor": "invalid"}, "cursor"),
    ]:
        response = viewer_client.get(_PATH, params=params)
        assert response.status_code == 400, response.json()
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert [detail["field"] for detail in error["details"]] == [field]


def test_d1_cursor_rejects_invalid_signature(
    viewer_client, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    older = detection_factory(zone, camera, detected_at=_EVENT_TIME)
    detection_factory(zone, camera, detected_at=_EVENT_TIME + timedelta(minutes=1))
    params = {"pagination": "cursor", "per_page": 1}
    _, meta = _history(viewer_client, **params)
    cursor = meta["next_cursor"]
    assert _ids(viewer_client, **params, cursor=cursor) == [older.id]

    signed, signature = cursor.rsplit(".", 1)
    invalid_signature = ("B" if signature.startswith("A") else "A") + signature[1:]
    response = viewer_client.get(_PATH, params={**params, "cursor": f"{signed}.{invalid_signature}"})
    assert response.status_code == 400, response.json()
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert [detail["field"] for detail in error["details"]] == ["cursor"]


def test_d1_cursor_resumes_after_committed_writes_delete_the_anchor(engine):
    with (
        master_rows(engine) as master,
        committed_auth(engine) as auth,
        TestClient(app, headers=auth.headers) as client,
        Session(engine, expire_on_commit=False) as writer,
    ):
        def flow(minutes: int) -> Detection:
            return Detection(
                kind="people_flow", direction="IN",
                detected_at=_EVENT_TIME + timedelta(minutes=minutes),
                zone_id=master.zone_id, camera_id=master.camera_id,
            )

        oldest, unread, anchor, removed, newest = (flow(n) for n in (0, 20, 30, 40, 50))
        writer.add_all([oldest, unread, anchor, removed, newest])
        writer.commit()

        new_head, backfill = flow(60), flow(10)
        writer.add_all([new_head, backfill])
        writer.delete(anchor)
        writer.delete(removed)
        writer.flush()

        params = {**master.params, "pagination": "cursor", "per_page": 3}
        data, meta = _history(client, **params)
        assert [row["id"] for row in data] == [newest.id, removed.id, anchor.id]
        cursor = meta["next_cursor"]
        assert cursor is not None

        writer.commit()
        data, meta = _history(client, **params, cursor=cursor)
        assert [row["id"] for row in data] == [unread.id, backfill.id, oldest.id]
        assert meta["next_cursor"] is None
        assert _ids(client, **params) == [new_head.id, newest.id, unread.id]


def test_d1_count_and_page_see_the_same_committed_snapshot(engine, monkeypatch):
    def request_session():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, request_session)
    with master_rows(engine) as master, committed_auth(engine) as auth, TestClient(app) as client:
        def insert_flow(timestamp):
            with Session(engine, expire_on_commit=False) as writer:
                row = Detection(
                    kind="people_flow", direction="IN", detected_at=timestamp,
                    zone_id=master.zone_id, camera_id=master.camera_id,
                )
                writer.add(row)
                writer.commit()
                return row.id

        old_id = insert_flow(_EVENT_TIME)
        new_id = None

        def commit_after_count(_conn, _cursor, statement, *_):
            nonlocal new_id
            if new_id is None and "count(" in statement.lower() and "FROM detections" in statement:
                new_id = insert_flow(_EVENT_TIME + timedelta(minutes=1))

        event.listen(engine, "after_cursor_execute", commit_after_count)
        try:
            before = client.get(_PATH, headers=auth.headers, params={"per_page": 1})
            after = client.get(_PATH, headers=auth.headers, params={"per_page": 1})
        finally:
            event.remove(engine, "after_cursor_execute", commit_after_count)

        for response, count, row_id in ((before, 1, old_id), (after, 2, new_id)):
            assert response.status_code == 200, response.json()
            payload = response.json()
            assert payload["meta"]["total"] == count
            assert [row["id"] for row in payload["data"]] == [row_id]


def test_d1_requires_bearer_and_accepts_admin_and_viewer(client, admin_client, viewer_client):
    for headers in ({}, {"Authorization": "Bearer invalid"}):
        response = client.get(_PATH, headers=headers)
        assert response.status_code == 401, response.json()
        assert response.headers["WWW-Authenticate"] == "Bearer"
    for authenticated in (admin_client, viewer_client):
        assert _history(authenticated)[0] == []

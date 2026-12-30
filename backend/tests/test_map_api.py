from datetime import UTC, datetime, timedelta

import pytest
from c6_helpers import committed_auth, master_rows
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_session
from app.main import app
from app.models import Floor
from app.services import occupancy

MAP = "/api/v1/map"
TRIANGLE = [[0, 0], [1, 0], [0, 1]]


def _floor(name: str, sort_order: int = 0) -> Floor:
    return Floor(
        name=name,
        sort_order=sort_order,
        image_url="https://example.invalid/floor.png",
        image_width=1201,
        image_height=1101,
    )


MIDNIGHT = datetime(2026, 12, 10, 17, tzinfo=UTC)
NOW = MIDNIGHT + timedelta(seconds=1, microseconds=123)


def test_floor_selection_and_access(session, viewer_client, admin_client, client):
    assert client.get(MAP).status_code == 401
    assert viewer_client.get(MAP).status_code == 404
    a = _floor("First", 50)
    b = _floor("Second")
    session.add_all([a, b])
    session.commit()
    assert viewer_client.get(MAP).json()["data"]["floor"] == {
        "id": a.id,
        "name": "First",
    }
    data = admin_client.get(MAP, params={"floor": b.id}).json()["data"]
    assert data["floor"]["name"] == "Second" and data["zones"] == data["cameras"] == []
    b.is_active = False
    session.commit()
    for bad in [b.id, 2147483647]:
        r = viewer_client.get(MAP, params={"floor": bad})
        assert (r.status_code, r.json()["error"]["code"]) == (404, "NOT_FOUND")


@pytest.mark.parametrize("bad", ["0", "-1", "1.0", "1.5", "abc", "", "2147483648"])
def test_invalid_floor(viewer_client, bad):
    r = viewer_client.get(MAP, params={"floor": bad})
    assert (r.status_code, r.json()["error"]["code"]) == (400, "VALIDATION_ERROR")


@pytest.mark.parametrize("field", ["image_url", "image_width", "image_height"])
def test_missing_floor_metadata_does_not_change_floor(session, viewer_client, field):
    incomplete = _floor("Incomplete")
    setattr(incomplete, field, None)
    session.add_all([incomplete, _floor("Ready")])
    session.commit()
    r = viewer_client.get(MAP)
    assert r.status_code == 404
    assert r.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Denah lantai belum dikonfigurasi",
    }


def test_geometry_is_scoped_independently_per_object(
    session, floor, zone_factory, camera_factory, viewer_client
):
    floor.image_url, floor.image_width, floor.image_height = (
        "https://example.invalid/1",
        300,
        200,
    )
    other = _floor("Other")
    session.add(other)
    session.commit()
    draw = zone_factory(shape=TRIANGLE)
    concave = [[0, 0], [1, 0], [1, 1], [0.5, 0.25], [0, 1]]
    draw_concave = zone_factory(shape=concave)
    retraced = [[0, 0], [1, 0], [1, 1], [1, 0], [0, 0]]
    invisible = zone_factory(shape=retraced)
    for invalid in [
        [],
        [[0, 0], [1, 1]],
        [[0, 0], [1, 1], [0.5, 0.5]],
        [[0, 0], [2, 0], [0, 1]],
    ]:
        zone_factory(shape=invalid)
    another = zone_factory(floor_id=other.id, shape=TRIANGLE)
    inactive = zone_factory(shape=TRIANGLE, is_active=False)
    placed = {"position_x": 0.5, "position_y": 0.9}
    cam = camera_factory(invisible, **placed, is_online=True, is_active=False)
    camera_factory(draw)
    camera_factory(inactive, **placed)
    camera_factory(another, **placed)
    d = viewer_client.get(MAP).json()["data"]
    assert [(z["id"], z["shape"]) for z in d["zones"]] == [
        (draw.id, {"type": "polygon", "points": TRIANGLE}),
        (draw_concave.id, {"type": "polygon", "points": concave}),
    ]
    assert d["cameras"] == [
        {
            "id": cam.id,
            "code": cam.code,
            "zone_id": invisible.id,
            "status": "offline",
            "position": {"x": 0.5, "y": 0.9},
        }
    ]


def test_camera_relocation_preserves_only_same_floor_marker(
    session,
    floor,
    zone_factory,
    camera_factory,
    detection_factory,
    admin_client,
    viewer_client,
):
    floor.image_url, floor.image_width, floor.image_height = (
        "https://example.invalid/1",
        300,
        200,
    )
    other = _floor("Other")
    session.add(other)
    session.commit()
    origin = zone_factory()
    same_floor = zone_factory()
    other_floor = zone_factory(floor_id=other.id)
    camera = camera_factory(
        origin, position_x=0, position_y=0.75, is_online=True, last_seen_at=NOW
    )
    camera_id, code = camera.id, camera.code
    detection = detection_factory(origin, camera)

    def move(zone):
        response = admin_client.put(
            f"/api/v1/cameras/{camera.id}",
            json={
                "name": camera.name,
                "stream_url": camera.stream_url,
                "zone_id": zone.id,
            },
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert (data["id"], data["code"], data["zone"]["id"], data["status"]) == (
            camera_id,
            code,
            zone.id,
            "online",
        )

    def markers(floor_id):
        response = viewer_client.get(MAP, params={"floor": floor_id})
        assert response.status_code == 200
        return response.json()["data"]["cameras"]

    move(same_floor)
    assert markers(floor.id) == [
        {
            "id": camera_id,
            "code": code,
            "zone_id": same_floor.id,
            "status": "online",
            "position": {"x": 0, "y": 0.75},
        }
    ]
    move(other_floor)
    session.refresh(camera)
    assert (camera.position_x, camera.position_y) == (None, None)
    assert camera.last_seen_at == NOW
    assert markers(floor.id) == markers(other.id) == []
    session.refresh(detection)
    assert (detection.zone_id, detection.camera_id) == (origin.id, camera.id)

    move(origin)
    assert markers(floor.id) == []


def test_live_counts_and_boundaries_match_o2(
    session,
    floor,
    zone_factory,
    camera_factory,
    detection_factory,
    viewer_client,
    monkeypatch,
):
    floor.image_url, floor.image_width, floor.image_height = (
        "https://example.invalid/1",
        300,
        200,
    )
    monkeypatch.setattr("app.routes.area_map.now_utc", lambda: NOW)
    monkeypatch.setattr(occupancy, "now_utc", lambda: NOW)
    wanted = {}
    for n, cap, pct, status in [
        (17, 20, 85, "warning"),
        (18, 20, 90, "critical"),
        (8499, 10000, 84.9, "safe"),
        (8999, 10000, 89.9, "warning"),
        (0, 10, 0, "safe"),
    ]:
        z = zone_factory(shape=TRIANGLE, capacity=cap)
        cam = camera_factory(z)
        session.execute(
            text(
                "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
                "SELECT 'people_flow', :t, :z, :c, 'IN' FROM generate_series(1,:n)"
            ),
            {"t": MIDNIGHT, "z": z.id, "c": cam.id, "n": n},
        )
        detection_factory(z, cam, detected_at=MIDNIGHT - timedelta(days=1, microseconds=1))
        detection_factory(z, cam, detected_at=NOW)
        detection_factory(
            z,
            cam,
            kind="safe_zone_violation",
            direction=None,
            violation_type="safety_line",
            detected_at=MIDNIGHT,
        )
        if n == 0:
            detection_factory(z, cam, direction="OUT", detected_at=MIDNIGHT)
        wanted[z.id] = (n, pct, status)
    data = viewer_client.get(MAP).json()["data"]
    assert data["updated_at"] == "2026-12-11T00:00:01.000123+07:00"
    assert data["thresholds"] == {"warning_pct": 85, "critical_pct": 90}
    o2 = viewer_client.get("/api/v1/occupancy/zones?period=live").json()["data"]
    for items, keys in [
        (data["zones"], [r["id"] for r in data["zones"]]),
        (o2, [r["zone"]["id"] for r in o2]),
    ]:
        assert {
            i: (r["current_count"], r["utilization_pct"], r["status"])
            for i, r in zip(keys, items, strict=True)
        } == wanted


def test_map_does_not_mix_concurrent_commits(engine, monkeypatch):
    def read_session():
        with Session(engine) as s:
            yield s

    monkeypatch.setitem(app.dependency_overrides, get_session, read_session)
    monkeypatch.setattr("app.routes.area_map.now_utc", lambda: NOW)
    counts = occupancy.current_counts
    with (
        master_rows(engine) as rows,
        committed_auth(engine) as auth,
        TestClient(app) as client,
    ):
        with engine.begin() as c:
            c.exec_driver_sql(
                "UPDATE floors SET image_url='https://example.invalid/1', image_width=300, image_height=200 WHERE id=%s",
                (rows.floor_id,),
            )
            c.exec_driver_sql(
                "UPDATE zones SET shape='[[0,0],[1,0],[0,1]]' WHERE id=%s",
                (rows.zone_id,),
            )
            c.exec_driver_sql(
                "UPDATE cameras SET position_x=0, position_y=1 WHERE id=%s",
                (rows.camera_id,),
            )

        def write_before_counts(session, **kwargs):
            monkeypatch.setattr(occupancy, "current_counts", counts)
            with engine.begin() as c:
                c.exec_driver_sql(
                    "UPDATE cameras SET is_online=true WHERE id=%s", (rows.camera_id,)
                )
                c.exec_driver_sql(
                    "INSERT INTO detections(kind,detected_at,zone_id,camera_id,direction) VALUES('people_flow',%s,%s,%s,'IN')",
                    (MIDNIGHT, rows.zone_id, rows.camera_id),
                )
            return counts(session, **kwargs)

        monkeypatch.setattr(occupancy, "current_counts", write_before_counts)
        for n, status in [(0, "offline"), (1, "online")]:
            d = client.get(
                MAP, params={"floor": rows.floor_id}, headers=auth.headers
            ).json()["data"]
            assert (d["zones"][0]["current_count"], d["cameras"][0]["status"]) == (
                n,
                status,
            )

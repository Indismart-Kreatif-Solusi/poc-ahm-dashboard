from datetime import UTC, datetime

import pytest
from c6_helpers import committed_auth, master_rows, set_camera_online
from fastapi.testclient import TestClient

from app.main import app
from app.models import Floor
from app.services import master

CAMERA_PAYLOAD = {
    "name": "Kamera Pintu",
    "stream_url": "rtsp://camera.local/stream",
    "zone_id": 1,
}


def test_list_cameras_empty(admin_client):
    response = admin_client.get("/api/v1/cameras")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [],
        "meta": {"total": 0, "online": 0, "offline": 0},
    }


def test_list_cameras_returns_details_and_counts(admin_client, zone_factory, camera_factory):
    zone = zone_factory(name="Zona Parkir", type="parking")
    camera_factory(
        zone,
        code="CAM-02",
        name="Online",
        is_active=True,
        is_online=True,
        last_seen_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    camera_factory(zone, code="CAM-01", name="Offline", is_active=True, is_online=False)
    camera_factory(
        zone, code="CAM-03", name="Nonaktif", is_active=False, is_online=True
    )

    body = admin_client.get("/api/v1/cameras").json()

    assert [item["code"] for item in body["data"]] == ["CAM-01", "CAM-02", "CAM-03"]
    assert body["meta"] == {"total": 3, "online": 1, "offline": 2}

    online = next(item for item in body["data"] if item["code"] == "CAM-02")
    assert online["status"] == "online"
    assert online["last_seen_at"] == "2026-01-01T07:00:00+07:00"
    assert online["zone"] == {
        "id": zone.id,
        "name": "Zona Parkir",
        "type": "parking",
        "type_label": "Parkir",
    }

    inactive = next(item for item in body["data"] if item["code"] == "CAM-03")
    assert inactive["status"] == "offline"


def test_list_cameras_uses_one_snapshot_during_heartbeat(engine, monkeypatch):
    path = "/api/v1/cameras"
    list_cameras = master.list_cameras
    with (
        master_rows(engine) as rows,
        committed_auth(engine) as auth,
        TestClient(app) as client,
    ):
        def list_then_commit(session, **filters):
            cameras = list_cameras(session, **filters)
            set_camera_online(engine, rows.camera_id)
            return cameras

        headers = auth.headers
        with monkeypatch.context() as patch:
            patch.setattr(master, "list_cameras", list_then_commit)
            first = client.get(path, headers=headers)
        second = client.get(path, headers=headers)

        assert first.status_code == second.status_code == 200
        before, after = first.json(), second.json()
        assert [(item["id"], item["status"]) for item in before["data"]] == [
            (rows.camera_id, "offline")
        ]
        assert before["meta"] == {"total": 1, "online": 0, "offline": 1}
        assert [(item["id"], item["status"]) for item in after["data"]] == [
            (rows.camera_id, "online")
        ]
        assert after["meta"] == {"total": 1, "online": 1, "offline": 0}


@pytest.mark.parametrize(
    ("status", "expected_codes"),
    [("online", ["CAM-ON"]), ("offline", ["CAM-OFF", "CAM-INACTIVE"])],
)
def test_list_cameras_filters_by_status(
    admin_client, zone_factory, camera_factory, status, expected_codes
):
    zone = zone_factory()
    camera_factory(zone, code="CAM-ON", name="Online", is_online=True)
    camera_factory(zone, code="CAM-OFF", name="Offline")
    camera_factory(zone, code="CAM-INACTIVE", name="Nonaktif", is_active=False)

    body = admin_client.get("/api/v1/cameras", params={"status": status}).json()

    assert [item["code"] for item in body["data"]] == expected_codes


def test_list_cameras_filters_by_zone(admin_client, zone_factory, camera_factory):
    zone_a = zone_factory(name="Zona A")
    zone_b = zone_factory(name="Zona B")
    camera_factory(zone_a, code="CAM-A")
    camera_factory(zone_b, code="CAM-B")

    body = admin_client.get("/api/v1/cameras", params={"zone_id": zone_a.id}).json()

    assert [item["code"] for item in body["data"]] == ["CAM-A"]
    assert body["meta"] == {"total": 2, "online": 0, "offline": 2}


def test_list_cameras_meta_is_fleet_wide_when_filtered(
    admin_client, zone_factory, camera_factory
):
    zone_a = zone_factory(name="Zona A")
    zone_b = zone_factory(name="Zona B")
    empty_zone = zone_factory(name="Zona Kosong")
    camera_factory(zone_a, code="CAM-A1", name="A Online 1", is_online=True)
    camera_factory(zone_a, code="CAM-A2", name="A Online 2", is_online=True)
    camera_factory(zone_b, code="CAM-B1", name="B Offline")

    by_zone = admin_client.get("/api/v1/cameras", params={"zone_id": zone_a.id}).json()
    assert [item["code"] for item in by_zone["data"]] == ["CAM-A1", "CAM-A2"]
    assert by_zone["meta"] == {"total": 3, "online": 2, "offline": 1}

    by_status = admin_client.get("/api/v1/cameras", params={"status": "online"}).json()
    assert [item["code"] for item in by_status["data"]] == ["CAM-A1", "CAM-A2"]
    assert by_status["meta"] == {"total": 3, "online": 2, "offline": 1}

    empty = admin_client.get("/api/v1/cameras", params={"zone_id": empty_zone.id})
    assert empty.status_code == 200
    assert empty.json() == {
        "success": True,
        "data": [],
        "meta": {"total": 3, "online": 2, "offline": 1},
    }


def test_list_cameras_combined_status_and_zone(admin_client, zone_factory, camera_factory):
    zone_a = zone_factory(name="Zona A")
    zone_b = zone_factory(name="Zona B")
    camera_factory(zone_a, code="CAM-A1", name="A Online", is_online=True)
    camera_factory(zone_a, code="CAM-A2", name="A Offline")
    camera_factory(zone_b, code="CAM-B1", name="B Online", is_online=True)

    body = admin_client.get(
        "/api/v1/cameras", params={"status": "online", "zone_id": zone_a.id}
    ).json()

    assert [item["code"] for item in body["data"]] == ["CAM-A1"]
    assert body["meta"] == {"total": 3, "online": 2, "offline": 1}


def test_list_cameras_natural_code_order(admin_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone, code="CAM-100", name="Seratus")
    camera_factory(zone, code="CAM-99", name="Sembilan Sembilan")
    camera_factory(zone, code="CAM-9", name="Sembilan")

    body = admin_client.get("/api/v1/cameras").json()

    assert [item["code"] for item in body["data"]] == ["CAM-9", "CAM-99", "CAM-100"]


@pytest.mark.parametrize("zone_id", [0, -1, "not-an-id", 2_147_483_648])
def test_list_cameras_rejects_invalid_zone_id(viewer_client, zone_id):
    response = viewer_client.get("/api/v1/cameras", params={"zone_id": zone_id})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "zone_id"


@pytest.mark.parametrize("zone_id", [1, 2_147_483_647])
def test_list_cameras_unknown_zone_returns_404(viewer_client, zone_id):
    response = viewer_client.get("/api/v1/cameras", params={"zone_id": zone_id})

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Zona tidak ditemukan",
    }


def test_list_cameras_rejects_unknown_status(admin_client):
    response = admin_client.get("/api/v1/cameras", params={"status": "idle"})

    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "status"


def test_create_camera(admin_client, zone_factory):
    zone = zone_factory()

    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Pintu Masuk", "stream_url": "rtsp://cam/1", "zone_id": zone.id},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["code"] == "CAM-01"
    assert data["is_active"] is True
    assert data["status"] == "offline"
    assert data["last_seen_at"] is None
    assert data["zone"] == {
        "id": zone.id,
        "name": zone.name,
        "type": zone.type,
        "type_label": "Parkir",
    }


def test_create_camera_inactive(admin_client, zone_factory):
    zone = zone_factory()

    response = admin_client.post(
        "/api/v1/cameras",
        json={
            "name": "Kamera Nonaktif",
            "stream_url": "rtsp://cam/1",
            "zone_id": zone.id,
            "is_active": False,
        },
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["is_active"] is False
    assert data["status"] == "offline"
    assert data["code"].startswith("CAM-")


def test_create_camera_allocates_codes_independently_of_name_prefix(
    admin_client, zone_factory, camera_factory
):
    zone = zone_factory()
    original = camera_factory(zone, code="CAM-07", name="Kamera Lama")
    original_id = original.id

    created = []
    for name, code in [("CAM-07 Pintu", "CAM-08"), ("CAM-07 Pintu Cadangan", "CAM-09")]:
        response = admin_client.post(
            "/api/v1/cameras",
            json={"name": name, "stream_url": "rtsp://cam/1", "zone_id": zone.id},
        )
        assert response.status_code == 201
        data = response.json()["data"]
        assert data["code"] == code
        assert data["name"] == name
        created.append(data)

    response = admin_client.get("/api/v1/cameras")
    assert response.status_code == 200
    existing, *new_cameras = response.json()["data"]
    assert (existing["id"], existing["code"], existing["name"]) == (
        original_id,
        "CAM-07",
        "Kamera Lama",
    )
    assert new_cameras == created


def test_create_camera_accepts_name_prefix_longer_than_code(admin_client, zone_factory):
    zone = zone_factory()
    name = "CAM-12345678901234567 Pintu"
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": name, "stream_url": "rtsp://cam/1", "zone_id": zone.id},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["code"] == "CAM-01"
    assert data["name"] == name


def test_create_camera_rejects_duplicate_name(admin_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone, name="Kamera Utama")

    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "  kamera utama  ", "stream_url": "rtsp://cam/2", "zone_id": zone.id},
    )

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "CONFLICT",
        "message": "Nama kamera sudah dipakai",
    }


def test_create_camera_unknown_zone_returns_400(admin_client):
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Kamera", "stream_url": "rtsp://cam/1", "zone_id": 999999},
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "zone_id", "message": "Zona tidak ditemukan"}]


@pytest.mark.parametrize("method", ["POST", "PUT"])
@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"name": "Kamera", "zone_id": 1}, "stream_url"),
        ({"name": "Kamera", "stream_url": "ftp://cam", "zone_id": 1}, "stream_url"),
        ({"name": "Kamera", "stream_url": "rtsp://cam", "zone_id": 0}, "zone_id"),
        ({"name": "", "stream_url": "rtsp://cam", "zone_id": 1}, "name"),
        (
            {"name": "Kamera", "stream_url": "rtsp://cam", "zone_id": 1, "extra": 1},
            "extra",
        ),
    ],
)
def test_camera_write_validation_errors(
    admin_client, zone_factory, camera_factory, method, payload, field
):
    path = "/api/v1/cameras"
    if method == "PUT":
        camera = camera_factory(zone_factory())
        path += f"/{camera.id}"
    response = admin_client.request(method, path, json=payload)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize("method", ["POST", "PUT"])
@pytest.mark.parametrize("value", [None, "false", 1], ids=["null", "string-false", "integer-one"])
def test_camera_write_rejects_non_boolean_is_active(
    admin_client, zone_factory, camera_factory, session, method, value
):
    zone = zone_factory()
    path = "/api/v1/cameras"
    if method == "PUT":
        camera = camera_factory(zone, name="Kamera Lama", is_active=False)
        path += f"/{camera.id}"
    before = admin_client.get("/api/v1/cameras")
    assert before.status_code == 200

    response = admin_client.request(
        method, path, json=CAMERA_PAYLOAD | {"zone_id": zone.id, "is_active": value}
    )

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert [detail["field"] for detail in body["error"]["details"]] == ["is_active"]
    session.expire_all()
    after = admin_client.get("/api/v1/cameras")
    assert after.status_code == 200
    assert after.json() == before.json()


@pytest.mark.parametrize(
    ("method", "initial", "active_field", "expected"),
    [
        pytest.param("POST", None, {"is_active": True}, True, id="create-true"),
        pytest.param("POST", None, {"is_active": False}, False, id="create-false"),
        pytest.param("POST", None, {}, True, id="create-default"),
        pytest.param("PUT", False, {"is_active": True}, True, id="update-true"),
        pytest.param("PUT", True, {"is_active": False}, False, id="update-false"),
        pytest.param("PUT", True, {}, True, id="keep-active"),
        pytest.param("PUT", False, {}, False, id="keep-inactive"),
    ],
)
def test_camera_write_persists_active_status(
    admin_client, zone_factory, camera_factory, session, method, initial, active_field, expected
):
    zone = zone_factory()
    path = "/api/v1/cameras"
    original_id = None
    if method == "PUT":
        original_id = camera_factory(zone, is_active=initial).id
        path += f"/{original_id}"

    response = admin_client.request(
        method, path, json=CAMERA_PAYLOAD | {"zone_id": zone.id} | active_field
    )

    assert response.status_code == (201 if method == "POST" else 200)
    data = response.json()["data"]
    assert data["is_active"] is expected
    if method == "PUT":
        assert data["id"] == original_id
    session.expire_all()
    listing = admin_client.get("/api/v1/cameras")
    assert listing.status_code == 200
    assert listing.json()["data"] == [data]


def test_camera_update_openapi_describes_omittable_boolean_without_default():
    spec = app.openapi()
    update = spec["paths"]["/api/v1/cameras/{camera_id}"]["put"]
    ref = update["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema = spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]

    assert set(schema["required"]) == {"name", "stream_url", "zone_id"}
    flag = schema["properties"]["is_active"]
    assert flag["type"] == "boolean"
    assert "default" not in flag


@pytest.mark.parametrize("value", [True, False, "1", 1.5])
def test_camera_rejects_non_integer_json_zone_id(admin_client, zone_factory, value):
    zone_factory(id=1)
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Kamera", "stream_url": "rtsp://cam", "zone_id": value},
    )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "zone_id"
    assert error["details"][0]["message"] != "Zona tidak ditemukan"


def test_camera_accepts_integral_float_zone_id(admin_client, zone_factory):
    zone = zone_factory()
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Kamera", "stream_url": "rtsp://cam", "zone_id": float(zone.id)},
    )
    assert response.status_code == 201
    assert response.json()["data"]["zone"]["id"] == zone.id


@pytest.mark.parametrize("url", [
    "rtsp://", "http:///path", "http://host:abc", "http://host:65536",
    "http://host:", "http://host:0", "http://bad host/path", "rtsp://[::1",
    "http://host/\x00", "\thttp://host", "http://ho\nst", "http://host/%zz",
    "http://[::1]garbage:80/", "http://[::1]garbage/",
    "http://[::1]:80:81/", "http://[::1]extra", "http://camera.local../",
])
def test_camera_rejects_malformed_stream_url(admin_client, url):
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Kamera", "stream_url": url, "zone_id": 1},
    )
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "stream_url"


@pytest.mark.parametrize("url", [
    "rtsp://user:pass@camera.local:554/live", "http://127.0.0.1:80/",
    "https://[::1]:443/stream", "http://camera.local./",
])
def test_camera_accepts_valid_stream_url(admin_client, zone_factory, url):
    zone = zone_factory()
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Kamera", "stream_url": url, "zone_id": zone.id},
    )
    assert response.status_code == 201
    assert response.json()["data"]["stream_url"] == url




def test_camera_rejects_nul_in_name(admin_client):
    response = admin_client.post(
        "/api/v1/cameras",
        json={"name": "Camera\x00", "stream_url": "rtsp://cam", "zone_id": 1},
    )

    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "name"


@pytest.mark.parametrize("name", ["CAM-08 changed", "cam-07 changed", "No prefix"])
def test_camera_update_renames_without_changing_code(
    admin_client, zone_factory, camera_factory, name
):
    zone = zone_factory()
    camera = camera_factory(zone, code="CAM-07")
    camera_factory(zone, code="CAM-08")
    payload = {"name": name, "stream_url": "rtsp://cam", "zone_id": zone.id}

    response = admin_client.put(f"/api/v1/cameras/{camera.id}", json=payload)

    assert response.status_code == 200
    assert response.json()["data"]["name"] == name
    assert response.json()["data"]["code"] == "CAM-07"
    cameras = admin_client.get("/api/v1/cameras")
    assert cameras.status_code == 200
    assert cameras.json()["data"][0] == response.json()["data"]


def test_update_camera(admin_client, zone_factory, camera_factory):
    zone_a = zone_factory(name="Zona A")
    zone_b = zone_factory(name="Zona B")
    camera = camera_factory(
        zone_a,
        code="CAM-01",
        name="Lama",
        stream_url="rtsp://old",
        is_active=True,
        is_online=True,
    )

    response = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json={
            "name": "Baru",
            "stream_url": "https://new/stream",
            "zone_id": zone_b.id,
            "is_active": False,
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Baru"
    assert data["stream_url"] == "https://new/stream"
    assert data["zone"]["id"] == zone_b.id
    assert data["is_active"] is False
    assert data["status"] == "offline"


@pytest.mark.parametrize("camera_id", [0, -1, "not-an-id", 2_147_483_648])
def test_update_camera_rejects_invalid_camera_id(admin_client, camera_id):
    response = admin_client.put(f"/api/v1/cameras/{camera_id}", json=CAMERA_PAYLOAD)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "camera_id"


@pytest.mark.parametrize("camera_id", [1, 2_147_483_647])
def test_update_camera_not_found(admin_client, camera_id):
    response = admin_client.put(f"/api/v1/cameras/{camera_id}", json=CAMERA_PAYLOAD)

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Kamera tidak ditemukan",
    }


@pytest.mark.parametrize("inactive_destination", [False, True], ids=["missing", "inactive"])
def test_update_camera_rejects_invalid_move_without_mutating_camera(
    admin_client, zone_factory, camera_factory, session, inactive_destination
):
    zone = zone_factory()
    camera = camera_factory(zone, position_x=0, position_y=0.75, is_active=False)
    destination_id = 2_147_483_647
    if inactive_destination:
        other = Floor(name="Lantai 2")
        session.add(other)
        session.flush()
        destination_id = zone_factory(floor_id=other.id, is_active=False).id

    response = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json=CAMERA_PAYLOAD | {"zone_id": destination_id, "is_active": True},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"] == [
        {"field": "zone_id", "message": "Zona tidak ditemukan"}
    ]
    session.refresh(camera)
    assert (camera.zone_id, camera.position_x, camera.position_y, camera.is_active) == (
        zone.id,
        0,
        0.75,
        False,
    )


def test_update_camera_rejects_duplicate_name(admin_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone, code="CAM-01", name="Kamera A")
    camera_factory(zone, code="CAM-02", name="Kamera B", stream_url="rtsp://cam/b")

    response = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json={
            "name": "kamera b",
            "stream_url": "rtsp://cam/a",
            "zone_id": zone.id,
            "is_active": True,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_update_camera_allows_keeping_own_name(admin_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone, name="Kamera A")

    response = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json={
            "name": "kamera a",
            "stream_url": "rtsp://cam/a",
            "zone_id": zone.id,
            "is_active": True,
        },
    )

    assert response.status_code == 200


def test_update_camera_in_inactive_zone_keeps_working(
    admin_client, zone_factory, camera_factory, session
):
    zone = zone_factory()
    camera = camera_factory(zone)
    zone.is_active = False
    session.add(zone)
    session.commit()

    response = admin_client.put(
        f"/api/v1/cameras/{camera.id}",
        json={
            "name": "Nama Baru",
            "stream_url": "rtsp://cam/baru",
            "zone_id": zone.id,
            "is_active": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["data"]["name"] == "Nama Baru"
    assert response.json()["data"]["zone"]["id"] == zone.id


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
@pytest.mark.parametrize(("method", "expected_status"), [("POST", 201), ("PUT", 200)])
def test_camera_write_uses_database_name_equality(
    admin_client, zone_factory, camera_factory, method, expected_status
):
    zone = zone_factory()
    inactive = camera_factory(zone_factory(), name="Kamera Pintu", is_active=False)
    payload = {**CAMERA_PAYLOAD, "zone_id": zone.id}
    path = "/api/v1/cameras"
    original = None
    if method == "PUT":
        original = camera_factory(zone, name="Kamera Lama")
        path += f"/{original.id}"

    conflict = admin_client.request(method, path, json={**payload, "name": "KAMERA PINTU"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONFLICT"

    response = admin_client.request(method, path, json={**payload, "name": "  Kamera Pintu  "})
    assert response.status_code == expected_status, response.json()
    data = response.json()["data"]
    assert data["name"] == "Kamera Pintu"
    assert data["zone"]["id"] == zone.id
    assert data["id"] != inactive.id
    if original is not None:
        assert (data["id"], data["code"]) == (original.id, original.code)

    renamed = admin_client.put(
        f"/api/v1/cameras/{data['id']}", json={**payload, "name": "KAMERA PINTU"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["data"] == {**data, "name": "KAMERA PINTU"}

import pytest

from app.models import Floor, Zone

ZONE_PAYLOAD = {"name": "Zona Parkir", "type": "parking", "capacity": 20}


def test_create_zone_rejects_capacity_overflow(admin_client):
    response = admin_client.post(
        "/api/v1/zones",
        json={"name": "Zona Besar", "type": "parking", "capacity": 2_147_483_648},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_list_zones_empty(admin_client):
    response = admin_client.get("/api/v1/zones")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [],
        "meta": {"total": 0, "total_capacity": 0},
    }


def test_list_zones_returns_active_zones_in_sort_order(admin_client, zone_factory):
    zone_factory(name="Zona B", sort_order=2, capacity=5)
    zone_factory(name="Zona A", sort_order=1, capacity=7)
    zone_factory(name="Zona Nonaktif", sort_order=0, is_active=False, capacity=100)

    body = admin_client.get("/api/v1/zones").json()

    assert [item["name"] for item in body["data"]] == ["Zona A", "Zona B"]
    assert body["meta"] == {"total": 2, "total_capacity": 12}
    assert body["data"][0]["type_label"] == "Parkir"


def test_list_zones_filters_by_type(admin_client, zone_factory):
    zone_factory(name="Parkir", type="parking")
    zone_factory(name="Masuk", type="entry_access")
    zone_factory(name="Keluar", type="exit_access")

    body = admin_client.get("/api/v1/zones", params={"type": "entry_access"}).json()

    assert [item["name"] for item in body["data"]] == ["Masuk"]
    assert body["meta"]["total"] == 1


def test_list_zones_rejects_unknown_type(admin_client):
    response = admin_client.get("/api/v1/zones", params={"type": "garage"})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "type"


def test_create_zone(admin_client, session, floor):
    response = admin_client.post(
        "/api/v1/zones",
        json={"name": "  Zona Baru  ", "type": "entry_access", "capacity": 3},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["name"] == "Zona Baru"
    assert data["type"] == "entry_access"
    assert data["type_label"] == "Akses masuk"
    assert data["capacity"] == 3

    zone = session.get(Zone, data["id"])
    assert zone is not None
    assert zone.floor_id == floor.id
    assert zone.sort_order == 1
    assert zone.is_active is True


def test_create_zone_rejects_duplicate_name(admin_client, zone_factory):
    zone_factory(name="Zona Parkir")

    response = admin_client.post(
        "/api/v1/zones", json={**ZONE_PAYLOAD, "name": "zona parkir"}
    )

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "CONFLICT",
        "message": "Nama zona sudah dipakai",
    }


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"name": "", "type": "parking", "capacity": 1}, "name"),
        ({"type": "parking", "capacity": 1}, "name"),
        ({"name": "Zona", "type": "garage", "capacity": 1}, "type"),
        ({"name": "Zona", "type": "parking", "capacity": 0}, "capacity"),
        ({"name": "Zona", "type": "parking", "capacity": 1, "extra": "x"}, "extra"),
    ],
)
def test_create_zone_validation_errors(admin_client, payload, field):
    response = admin_client.post("/api/v1/zones", json=payload)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


@pytest.mark.parametrize("value", [True, False, "1", 1.5, 0])
def test_zone_rejects_invalid_json_capacity(admin_client, value):
    response = admin_client.post("/api/v1/zones", json={**ZONE_PAYLOAD, "capacity": value})
    assert response.status_code == 400


def test_zone_accepts_integral_float_capacity(admin_client, floor):
    response = admin_client.post("/api/v1/zones", json={**ZONE_PAYLOAD, "capacity": 1.0})
    assert response.status_code == 201
    assert response.json()["data"]["capacity"] == 1


def test_zone_rejects_nul_in_name(admin_client):
    response = admin_client.post("/api/v1/zones", json={**ZONE_PAYLOAD, "name": "Zone\x00"})
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "name"


def test_create_zone_requires_a_floor(admin_client):
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Zona", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "INTERNAL_ERROR",
        "message": "Floor belum dikonfigurasi",
    }


def test_update_zone(admin_client, zone_factory):
    zone = zone_factory(name="Lama", type="parking", capacity=5)

    response = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "Baru", "type": "exit_access", "capacity": 9},
    )

    assert response.status_code == 200
    assert response.json()["data"] == {
        "id": zone.id,
        "name": "Baru",
        "type": "exit_access",
        "type_label": "Akses keluar",
        "capacity": 9,
    }


@pytest.mark.parametrize("zone_id", [0, -1, "not-an-id", 2_147_483_648])
def test_update_zone_rejects_invalid_zone_id(admin_client, zone_id):
    response = admin_client.put(f"/api/v1/zones/{zone_id}", json=ZONE_PAYLOAD)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "zone_id"


@pytest.mark.parametrize("zone_id", [1, 2_147_483_647])
def test_update_zone_not_found(admin_client, zone_id):
    response = admin_client.put(f"/api/v1/zones/{zone_id}", json=ZONE_PAYLOAD)

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Zona tidak ditemukan",
    }


def test_update_zone_rejects_duplicate_name(admin_client, zone_factory):
    zone = zone_factory(name="Zona A")
    zone_factory(name="Zona B")

    response = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "zona b", "type": "parking", "capacity": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_update_zone_allows_keeping_own_name(admin_client, zone_factory):
    zone = zone_factory(name="Zona A", capacity=5)

    response = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "zona a", "type": "parking", "capacity": 8},
    )

    assert response.status_code == 200
    assert response.json()["data"]["capacity"] == 8


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
@pytest.mark.parametrize(("method", "expected_status"), [("POST", 201), ("PUT", 200)])
def test_zone_write_uses_database_name_equality(
    admin_client, session, floor, zone_factory, method, expected_status
):
    other_floor = Floor(name="Lantai Lain")
    session.add(other_floor)
    session.flush()
    inactive = zone_factory(name="Blok Utara", floor_id=other_floor.id, is_active=False)
    path = "/api/v1/zones"
    original_id = None
    if method == "PUT":
        original_id = zone_factory(name="Zona Lama").id
        path += f"/{original_id}"

    conflict = admin_client.request(method, path, json={**ZONE_PAYLOAD, "name": "BLOK UTARA"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONFLICT"

    response = admin_client.request(method, path, json={**ZONE_PAYLOAD, "name": "  BloK Utara  "})
    assert response.status_code == expected_status, response.json()
    data = response.json()["data"]
    assert data["name"] == "BloK Utara"
    assert data["id"] != inactive.id
    if original_id is not None:
        assert data["id"] == original_id

    renamed = admin_client.put(
        f"/api/v1/zones/{data['id']}", json={**ZONE_PAYLOAD, "name": "BLOK UTARA"}
    )
    assert renamed.status_code == 200
    assert (renamed.json()["data"]["id"], renamed.json()["data"]["name"]) == (
        data["id"], "BLOK UTARA"
    )
    stored = session.get(Zone, data["id"])
    assert stored is not None
    assert (stored.floor_id, stored.name) == (floor.id, "BLOK UTARA")
    assert (inactive.floor_id, inactive.name, inactive.is_active) == (
        other_floor.id, "Blok Utara", False
    )

import pytest

from app.models import Zone

ZONE_PAYLOAD = {"name": "Zona Parkir", "type": "parking", "capacity": 20}


def test_list_zones_empty(client):
    response = client.get("/api/v1/zones")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": [],
        "meta": {"total": 0, "total_capacity": 0},
    }


def test_list_zones_returns_active_zones_in_sort_order(client, zone_factory):
    zone_factory(name="Zona B", sort_order=2, capacity=5)
    zone_factory(name="Zona A", sort_order=1, capacity=7)
    zone_factory(name="Zona Nonaktif", sort_order=0, is_active=False, capacity=100)

    body = client.get("/api/v1/zones").json()

    assert [item["name"] for item in body["data"]] == ["Zona A", "Zona B"]
    assert body["meta"] == {"total": 2, "total_capacity": 12}
    assert body["data"][0]["type_label"] == "Parkir"


def test_list_zones_filters_by_type(client, zone_factory):
    zone_factory(name="Parkir", type="parking")
    zone_factory(name="Masuk", type="entry_access")
    zone_factory(name="Keluar", type="exit_access")

    body = client.get("/api/v1/zones", params={"type": "entry_access"}).json()

    assert [item["name"] for item in body["data"]] == ["Masuk"]
    assert body["meta"]["total"] == 1


def test_list_zones_rejects_unknown_type(client):
    response = client.get("/api/v1/zones", params={"type": "garage"})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "type"


def test_create_zone(client, session, floor):
    response = client.post(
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


def test_create_zone_rejects_duplicate_name(client, zone_factory):
    zone_factory(name="Zona Parkir")

    response = client.post(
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
def test_create_zone_validation_errors(client, payload, field):
    response = client.post("/api/v1/zones", json=payload)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


def test_create_zone_requires_a_floor(client):
    response = client.post(
        "/api/v1/zones", json={"name": "Zona", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "INTERNAL_ERROR",
        "message": "Floor belum dikonfigurasi",
    }


def test_update_zone(client, zone_factory):
    zone = zone_factory(name="Lama", type="parking", capacity=5)

    response = client.put(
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


def test_update_zone_not_found(client):
    response = client.put("/api/v1/zones/999999", json=ZONE_PAYLOAD)

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Zona tidak ditemukan",
    }


def test_update_zone_rejects_duplicate_name(client, zone_factory):
    zone = zone_factory(name="Zona A")
    zone_factory(name="Zona B")

    response = client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "zona b", "type": "parking", "capacity": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_update_zone_allows_keeping_own_name(client, zone_factory):
    zone = zone_factory(name="Zona A", capacity=5)

    response = client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "zona a", "type": "parking", "capacity": 8},
    )

    assert response.status_code == 200
    assert response.json()["data"]["capacity"] == 8

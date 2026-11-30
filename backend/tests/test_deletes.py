from app.models import Camera, Zone


def test_delete_zone_returns_204(admin_client, session, zone_factory):
    zone = zone_factory()

    response = admin_client.delete(f"/api/v1/zones/{zone.id}")

    assert response.status_code == 204
    assert response.content == b""
    assert session.get(Zone, zone.id) is None


def test_delete_zone_not_found(admin_client):
    response = admin_client.delete("/api/v1/zones/999999")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Zona tidak ditemukan",
    }


def test_delete_zone_with_camera_conflict(admin_client, session, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone)

    response = admin_client.delete(f"/api/v1/zones/{zone.id}")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["message"] == "Zona masih dipakai kamera"
    assert session.get(Zone, zone.id) is not None


def test_delete_zone_with_detection_conflict(
    admin_client, session, zone_factory, camera_factory, detection_factory
):
    zone_a = zone_factory()
    zone_b = zone_factory()
    camera_b = camera_factory(zone_b)
    detection_factory(zone_a, camera_b)

    response = admin_client.delete(f"/api/v1/zones/{zone_a.id}")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
    session.rollback()
    assert session.get(Zone, zone_a.id) is not None


def test_delete_camera_returns_204(admin_client, session, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)

    response = admin_client.delete(f"/api/v1/cameras/{camera.id}")

    assert response.status_code == 204
    assert response.content == b""
    assert session.get(Camera, camera.id) is None


def test_delete_camera_not_found(admin_client):
    response = admin_client.delete("/api/v1/cameras/999999")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "Kamera tidak ditemukan",
    }


def test_delete_camera_with_detection_conflict(
    admin_client, session, zone_factory, camera_factory, detection_factory
):
    zone = zone_factory()
    camera = camera_factory(zone)
    detection_factory(zone, camera)

    response = admin_client.delete(f"/api/v1/cameras/{camera.id}")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["message"] == "Data terkait masih dipakai atau tidak ditemukan"
    session.rollback()
    assert session.get(Camera, camera.id) is not None

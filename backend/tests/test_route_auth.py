"""Route-level auth wiring: reads need login, writes need admin."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.core.middleware import PUBLIC_PATHS
from app.core.security import create_access_token, decode_token
from app.main import app
from app.models import AuthSession, Camera, Zone
from app.services.auth import login

ZONE_PAYLOAD = {"name": "Zona Auth", "type": "parking", "capacity": 10}


def _dependency_names(route) -> set[str]:
    names: set[str] = set()
    stack = list(route.dependant.dependencies)
    while stack:
        dependency = stack.pop()
        name = getattr(dependency.call, "__name__", None)
        if name is not None:
            names.add(name)
        stack.extend(dependency.dependencies)
    return names


def test_every_api_route_is_public_or_authenticated():
    pending = list(app.routes)
    checked = set()
    while pending:
        route = pending.pop()
        effective_candidates = getattr(route, "effective_candidates", None)
        if effective_candidates is not None:
            pending.extend(effective_candidates())
            continue
        path = getattr(route, "path", "")
        if not path.startswith("/api/v1") or path in PUBLIC_PATHS:
            continue
        assert getattr(route, "dependant", None) is not None, path
        names = _dependency_names(route)
        if path == "/api/v1/detections/export":
            assert "require_verified_access_payload" in names, path
            assert "get_session" not in names, path
        else:
            assert "get_current_user" in names, path
        checked.add(path)
    assert "/api/v1/auth/me" in checked
    assert "/api/v1/auth/logout" in checked
    assert "/api/v1/zones" in checked
    assert "/api/v1/cameras/event-counts" in checked
    assert "/api/v1/cameras/event-counts/stream" in checked
    assert "/api/v1/detections/export" in checked
    assert "/api/v1/stream/events" in checked


def _camera_payload(zone_id: int) -> dict:
    return {
        "name": "Kamera Auth",
        "stream_url": "rtsp://camera.local/stream",
        "zone_id": zone_id,
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/zones"),
        ("post", "/api/v1/zones"),
        ("put", "/api/v1/zones/1"),
        ("delete", "/api/v1/zones/1"),
        ("get", "/api/v1/cameras"),
        ("get", "/api/v1/cameras/event-counts"),
        ("get", "/api/v1/cameras/event-counts/stream"),
        ("get", "/api/v1/stream/events"),
        ("post", "/api/v1/cameras"),
        ("put", "/api/v1/cameras/1"),
        ("delete", "/api/v1/cameras/1"),
    ],
)
def test_master_routes_require_bearer_token(client, method, path):
    kwargs = {}
    if method in {"post", "put"}:
        kwargs["json"] = ZONE_PAYLOAD if "zones" in path else _camera_payload(1)

    response = getattr(client, method)(path, **kwargs)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_missing_token_uses_contract_envelope_and_challenge(client):
    response = client.get("/api/v1/zones")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {
        "success": False,
        "error": {"code": "UNAUTHORIZED", "message": "Bearer token wajib dikirim"},
    }


def test_viewer_can_read_zones_and_cameras(
    viewer_client, zone_factory, camera_factory
):
    zone = zone_factory()
    camera_factory(zone)

    zones = viewer_client.get("/api/v1/zones")
    cameras = viewer_client.get("/api/v1/cameras")

    assert zones.status_code == 200
    assert cameras.status_code == 200
    assert zones.json()["success"] is True
    assert cameras.json()["success"] is True


def test_viewer_cannot_create_zone(viewer_client):
    response = viewer_client.post("/api/v1/zones", json=ZONE_PAYLOAD)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_cannot_update_zone(viewer_client, zone_factory):
    zone = zone_factory()

    response = viewer_client.put(f"/api/v1/zones/{zone.id}", json=ZONE_PAYLOAD)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_cannot_delete_zone(viewer_client, zone_factory, session):
    zone = zone_factory()

    response = viewer_client.delete(f"/api/v1/zones/{zone.id}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert session.get(Zone, zone.id) is not None


def test_viewer_cannot_create_camera(viewer_client, zone_factory):
    zone = zone_factory()

    response = viewer_client.post("/api/v1/cameras", json=_camera_payload(zone.id))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_cannot_update_camera(viewer_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)

    response = viewer_client.put(
        f"/api/v1/cameras/{camera.id}", json=_camera_payload(zone.id)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_cannot_delete_camera(
    viewer_client, zone_factory, camera_factory, session
):
    zone = zone_factory()
    camera = camera_factory(zone)

    response = viewer_client.delete(f"/api/v1/cameras/{camera.id}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert session.get(Camera, camera.id) is not None


def test_admin_can_write_master_data(admin_client, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)

    created = admin_client.post("/api/v1/zones", json=ZONE_PAYLOAD)
    updated = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "Zona Baru", "type": "parking", "capacity": 20},
    )
    deleted = admin_client.delete(f"/api/v1/cameras/{camera.id}")

    assert created.status_code == 201
    assert updated.status_code == 200
    assert deleted.status_code == 204


def test_viewer_gets_403_before_404(viewer_client):
    response = viewer_client.put("/api/v1/zones/999999", json=ZONE_PAYLOAD)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_update_zone_gets_403_before_invalid_path_id(viewer_client):
    response = viewer_client.put("/api/v1/zones/2147483648", json=ZONE_PAYLOAD)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_viewer_delete_missing_camera_gets_403(viewer_client):
    response = viewer_client.delete("/api/v1/cameras/999999")

    assert response.status_code == 403


def test_malformed_body_without_token_gets_401(client):
    response = client.post(
        "/api/v1/zones",
        content=b"{",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_unknown_api_path_requires_token(client):
    response = client.get("/api/v1/nope")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_invalid_token_rejected_before_body(client):
    response = client.post(
        "/api/v1/zones",
        content=b"{",
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer bukan-token",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {"code": "UNAUTHORIZED", "message": "Token tidak valid"},
    }
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_missing_token_rejected_before_invalid_query_id(client):
    response = client.get("/api/v1/cameras", params={"zone_id": 0})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_invalid_token_rejected_before_invalid_path_id(client):
    response = client.put(
        "/api/v1/zones/2147483648",
        json=ZONE_PAYLOAD,
        headers={"Authorization": "Bearer bukan-token"},
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    ("invalid_state", "message"),
    [
        ("revoked_and_inactive", "Sesi tidak berlaku"),
        ("expired", "Sesi tidak berlaku"),
        ("missing", "Sesi tidak berlaku"),
        ("mismatched_subject", "Sesi tidak berlaku"),
        ("inactive", "User tidak aktif"),
    ],
)
def test_invalid_session_rejected_before_routing_and_body(
    client, user_factory, session, invalid_state, message
):
    user = user_factory()
    tokens = login(session, user.username, "secret")
    access_token = tokens["access_token"]
    payload = decode_token(access_token, "access")
    auth_session = session.get(AuthSession, uuid.UUID(payload["sid"]))
    if invalid_state == "revoked_and_inactive":
        auth_session.revoked_at = datetime.now(UTC)
        user.is_active = False
    elif invalid_state == "expired":
        auth_session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif invalid_state == "missing":
        session.delete(auth_session)
    elif invalid_state == "mismatched_subject":
        other_user = user_factory()
        assert other_user.id is not None
        access_token, _ = create_access_token(
            other_user.id, auth_session.id, auth_session.expires_at
        )
    else:
        user.is_active = False
    session.commit()
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    response = client.post("/api/v1/zones", content=b"{", headers=headers)
    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {"code": "UNAUTHORIZED", "message": message},
    }
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert client.get("/api/v1/nope", headers=headers).status_code == 401


def test_valid_session_reaches_routing_and_body_validation(client, user_factory, session):
    user = user_factory()
    tokens = login(session, user.username, "secret")
    headers = {"Authorization": f"Bearer {tokens['access_token']}", "Content-Type": "application/json"}
    assert client.post("/api/v1/zones", content=b"{", headers=headers).status_code == 400
    assert client.get("/api/v1/nope", headers=headers).status_code == 404


def test_inactive_zone_hidden_from_camera_create(admin_client, zone_factory):
    zone = zone_factory(is_active=False)

    response = admin_client.post("/api/v1/cameras", json=_camera_payload(zone.id))

    assert response.status_code == 400
    assert response.json()["error"]["details"] == [
        {"field": "zone_id", "message": "Zona tidak ditemukan"}
    ]


def test_inactive_zone_hidden_from_camera_filter(admin_client, zone_factory):
    zone = zone_factory(is_active=False)

    response = admin_client.get("/api/v1/cameras", params={"zone_id": zone.id})

    assert response.status_code == 404


def test_inactive_user_token_rejected_by_read_routes(client, user_factory, session):
    user = user_factory()
    token = login(session, user.username, "secret")["access_token"]
    user.is_active = False
    session.commit()
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/zones", headers=headers).status_code == 401
    assert client.get("/api/v1/cameras", headers=headers).status_code == 401


def test_trailing_slash_is_still_protected(client):
    assert client.get("/api/v1/zones/").status_code == 401


@pytest.mark.parametrize("path", ["/api/v2/zones", "/API/V1/ZONES"])
def test_unregistered_path_stays_404(client, path):
    assert client.get(path).status_code == 404


def test_head_requires_token(client):
    assert client.head("/api/v1/zones").status_code == 401


def test_cors_preflight_does_not_require_token(client):
    response = client.options(
        "/api/v1/zones",
        headers={
            "Origin": settings.FRONTEND_HOST,
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/health", "/openapi.json", "/docs"])
def test_public_endpoints_do_not_require_token(client, path):
    assert client.get(path).status_code == 200

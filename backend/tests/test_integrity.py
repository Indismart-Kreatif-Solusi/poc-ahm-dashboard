import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.core.errors import integrity_handler
from app.models import Detection
from app.services import master


class _Orig(Exception):
    def __init__(self, sqlstate: str, constraint: str | None = None) -> None:
        self.sqlstate = sqlstate
        self.diag = SimpleNamespace(constraint_name=constraint)


def _exc(sqlstate: str, constraint: str | None = None) -> IntegrityError:
    return IntegrityError("stmt", {}, _Orig(sqlstate, constraint))


def _run(exc: IntegrityError):
    return asyncio.run(integrity_handler(Request({"type": "http"}), exc))


def _body(response) -> dict:
    return json.loads(bytes(response.body))


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "status", "code", "message"),
    [
        ("23505", "uq_zones_name_lower", 409, "CONFLICT", "Nama zona sudah dipakai"),
        (
            "23505",
            "uq_cameras_name_lower",
            409,
            "CONFLICT",
            "Nama kamera sudah dipakai",
        ),
        ("23505", "uq_cameras_code_lower", 409, "CONFLICT", "Kode kamera sudah dipakai"),
        ("23505", None, 409, "CONFLICT", "Data sudah ada"),
        ("23503", None, 409, "CONFLICT", "Data terkait masih dipakai atau tidak ditemukan"),
        ("23514", None, 400, "VALIDATION_ERROR", "Input tidak valid"),
        ("99999", None, 500, "INTERNAL_ERROR", "Terjadi kesalahan server"),
    ],
)
def test_integrity_handler_mapping(sqlstate, constraint, status, code, message):
    response = _run(_exc(sqlstate, constraint))

    assert response.status_code == status
    assert _body(response)["error"] == {"code": code, "message": message}


def test_duplicate_race_returns_409(admin_client, session, floor, monkeypatch):
    def boom() -> None:
        raise _exc("23505", "uq_zones_name_lower")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Nama zona sudah dipakai"


def test_check_violation_returns_400(admin_client, session, floor, monkeypatch):
    def boom() -> None:
        raise _exc("23514")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_delete_race_returns_409(admin_client, session, zone_factory, monkeypatch):
    zone = zone_factory()

    def boom() -> None:
        raise _exc("23503")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.delete(f"/api/v1/zones/{zone.id}")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Data terkait masih dipakai atau tidak ditemukan"


def test_unknown_integrity_error_returns_500(
    admin_client, session, floor, monkeypatch
):
    def boom() -> None:
        raise _exc("99999")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_real_unique_violation_returns_409(admin_client, session, zone_factory, monkeypatch):

    zone_factory(name="Real Race")
    monkeypatch.setattr(master, "name_taken", lambda *args, **kwargs: False)

    response = admin_client.post(
        "/api/v1/zones",
        json={"name": "Real Race", "type": "parking", "capacity": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Nama zona sudah dipakai"

    session.rollback()
    assert admin_client.get("/api/v1/zones").status_code == 200

def test_stale_data_error_returns_404(admin_client, session, zone_factory, monkeypatch):
    zone = zone_factory()

    def boom() -> None:
        raise StaleDataError("UPDATE statement on table 'zones' expected to update 1 row(s); 0 were matched.")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "Zona Baru", "type": "parking", "capacity": 2},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_people_flow_direction_null_rejected(session, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)
    session.add(
        Detection(
            kind="people_flow",
            detected_at=datetime(2026, 1, 1, tzinfo=UTC),
            zone_id=zone.id,
            camera_id=camera.id,
        )
    )

    with pytest.raises(IntegrityError) as exc_info:
        session.commit()
    orig = cast(_Orig, exc_info.value.orig)
    assert orig.diag.constraint_name == "ck_detections_kind_fields"
    session.rollback()




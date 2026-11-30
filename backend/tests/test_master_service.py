from datetime import UTC, datetime

import pytest

from app.core.errors import AppError
from app.models import Camera, Floor, Zone
from app.services import master


def test_zone_type_labels():
    assert master.zone_type_label("parking") == "Parkir"
    assert master.zone_type_label("entry_access") == "Akses masuk"
    assert master.zone_type_label("exit_access") == "Akses keluar"
    assert master.zone_type_label("unknown") == "unknown"


def test_first_floor_returns_lowest_active_floor(session):
    inactive = Floor(name="Lantai Nonaktif", is_active=False)
    session.add(inactive)
    session.commit()
    active = Floor(name="Lantai Aktif", is_active=True)
    session.add(active)
    session.commit()

    assert master.first_floor(session).id == active.id


def test_first_floor_raises_when_none_active(session):
    with pytest.raises(AppError) as exc_info:
        master.first_floor(session)

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "INTERNAL_ERROR"


def test_create_zone_appends_after_highest_sort_order(session, floor, zone_factory):
    zone_factory(sort_order=4)

    data = master.create_zone(session, name=" Baru ", type_="parking", capacity=3)
    zone = session.get(Zone, data["id"])
    assert zone.name == "Baru"
    assert zone.sort_order == 5
    assert zone.floor_id == floor.id
    assert zone.is_active is True


def test_list_zones_excludes_inactive_and_filters_type(session, zone_factory):
    zone_factory(name="Parkir", type="parking", sort_order=2)
    zone_factory(name="Masuk", type="entry_access", sort_order=1)
    zone_factory(name="Nonaktif", is_active=False)

    assert [zone.name for zone in master.list_zones(session)] == ["Masuk", "Parkir"]
    assert [zone.name for zone in master.list_zones(session, "parking")] == ["Parkir"]


def test_name_taken_is_case_insensitive(session, zone_factory):
    zone = zone_factory(name="Zona Parkir")

    assert master.name_taken(session, Zone, "  ZONA PARKIR  ") is True
    assert master.name_taken(session, Zone, "Zona Lain") is False
    assert (
        master.name_taken(session, Zone, "zona parkir", exclude_id=zone.id) is False
    )


def test_create_camera_generates_next_code(session, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone, code="CAM-01")
    camera_factory(zone, code="CAM-09", name="Kamera 9")

    camera = master.create_camera(
        session,
        name="Kamera Baru",
        stream_url="rtsp://new",
        zone_id=zone.id,
        is_active=True,
    )

    assert camera["code"] == "CAM-10"
    assert camera["status"] == "offline"


def test_create_camera_reuses_code_from_name(session, zone_factory):
    zone = zone_factory()

    camera = master.create_camera(
        session,
        name="cam-07 pintu",
        stream_url="rtsp://new",
        zone_id=zone.id,
        is_active=True,
    )

    assert camera["code"] == "CAM-07"


def test_create_camera_rejects_taken_name_code(session, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone, code="CAM-07")

    with pytest.raises(AppError) as exc_info:
        master.create_camera(
            session, name="CAM-07 pintu", stream_url="rtsp://new",
            zone_id=zone.id, is_active=True,
        )
    assert exc_info.value.status_code == 409


@pytest.mark.parametrize(
    ("is_active", "is_online", "expected"),
    [
        (True, True, "online"),
        (True, False, "offline"),
        (False, True, "offline"),
        (False, False, "offline"),
    ],
)
def test_camera_status(is_active, is_online, expected):
    camera = Camera(
        zone_id=1,
        code="CAM-01",
        name="Kamera",
        stream_url="rtsp://cam",
        is_active=is_active,
        is_online=is_online,
    )

    assert master.camera_status(camera) == expected


def test_camera_detail_formats_last_seen_in_wib(zone_factory):
    zone = zone_factory(name="Zona Parkir", type="parking")
    camera = Camera(
        id=1,
        zone_id=zone.id,
        code="CAM-01",
        name="Kamera",
        stream_url="rtsp://cam",
        is_active=True,
        is_online=True,
        last_seen_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    assert master.camera_detail(camera, zone) == {
        "id": 1,
        "code": "CAM-01",
        "name": "Kamera",
        "stream_url": "rtsp://cam",
        "is_active": True,
        "status": "online",
        "last_seen_at": "2026-01-01T07:00:00+07:00",
        "zone": {
            "id": zone.id,
            "name": "Zona Parkir",
            "type": "parking",
            "type_label": "Parkir",
        },
    }


def test_create_camera_rejects_name_code_exceeding_column(session, zone_factory):
    zone = zone_factory()
    with pytest.raises(AppError) as exc_info:
        master.create_camera(
            session, name="CAM-12345678901234567", stream_url="rtsp://new",
            zone_id=zone.id, is_active=True,
        )
    assert exc_info.value.status_code == 400


def test_create_camera_counts_lowercase_codes(session, zone_factory, camera_factory):
    zone = zone_factory()
    camera_factory(zone, code="cam-01")

    camera = master.create_camera(
        session,
        name="Kamera Baru",
        stream_url="rtsp://new",
        zone_id=zone.id,
        is_active=True,
    )

    assert camera["code"] == "CAM-02"


def test_create_camera_rejects_code_overflow(
    session, zone_factory, camera_factory
):
    zone = zone_factory()
    camera_factory(zone, code="CAM-9999999999999999")

    with pytest.raises(AppError, match="Kode kamera sudah habis"):
        master.create_camera(
            session,
            name="Kamera Baru",
            stream_url="rtsp://new",
            zone_id=zone.id,
            is_active=True,
        )

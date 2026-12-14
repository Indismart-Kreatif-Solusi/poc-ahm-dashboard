"""Seed master `floors`, `zones`, `cameras`, dan akun admin/viewer."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.config import settings
from app.core.security import hash_password
from app.core.username import username_key, username_key_sql
from app.database import engine
from app.models import Camera, Floor, User, Zone
from app.services.master import lock_camera_codes, lower_equals


class FloorSeed(TypedDict):
    name: str
    image_url: str
    image_width: int
    image_height: int
    sort_order: int


class ZoneSeed(TypedDict):
    name: str
    type: str
    capacity: int
    sort_order: int
    shape: list[list[float]]


class CameraSeed(TypedDict):
    code: str
    name: str
    stream_url: str
    zone: str
    is_active: bool
    is_online: bool
    last_seen_at: datetime | None
    position_x: Decimal | None
    position_y: Decimal | None


FLOOR: FloorSeed = {
    "name": "Basement P1",
    "image_url": "https://cdn.ahm.local/maps/basement-p1.png",
    "image_width": 1201,
    "image_height": 1101,
    "sort_order": 0,
}

# `shape` = array titik [x, y] relatif 0-1 terhadap gambar denah.
# Frontend memakai {type: "polygon", points: [...]}; backend menyimpan points saja.
ZONES: list[ZoneSeed] = [
    {
        "name": "Area Tengah",
        "type": "parking",
        "capacity": 500,
        "sort_order": 0,
        "shape": [[0.254, 0.415], [0.793, 0.415], [0.793, 0.588], [0.254, 0.588]],
    },
    {
        "name": "Ramp Masuk",
        "type": "entry_access",
        "capacity": 150,
        "sort_order": 1,
        "shape": [[0.13, 0.219], [0.25, 0.219], [0.25, 0.289], [0.13, 0.289]],
    },
    {
        "name": "Blok Utara",
        "type": "parking",
        "capacity": 450,
        "sort_order": 2,
        "shape": [[0.292, 0.138], [0.743, 0.138], [0.743, 0.242], [0.292, 0.242]],
    },
    {
        "name": "Blok Selatan",
        "type": "parking",
        "capacity": 550,
        "sort_order": 3,
        "shape": [[0.18, 0.688], [0.874, 0.688], [0.874, 0.826], [0.18, 0.826]],
    },
    {
        "name": "Gerbang Keluar",
        "type": "exit_access",
        "capacity": 150,
        "sort_order": 4,
        "shape": [[0.817, 0.819], [0.982, 0.819], [0.982, 0.879], [0.817, 0.879]],
    },
]

CAMERAS: list[CameraSeed] = [
    {
        "code": "CAM-01",
        "name": "CAM-01 Ramp Masuk",
        "stream_url": "rtsp://10.20.1.11:554/stream1",
        "zone": "Ramp Masuk",
        "is_active": True,
        "is_online": True,
        "last_seen_at": datetime(2026, 11, 16, 9, 35, tzinfo=UTC),
        "position_x": Decimal("0.13"),
        "position_y": Decimal("0.255"),
    },
    {
        "code": "CAM-02",
        "name": "CAM-02 Area Tengah A",
        "stream_url": "rtsp://10.20.1.12:554/stream1",
        "zone": "Area Tengah",
        "is_active": True,
        "is_online": True,
        "last_seen_at": datetime(2026, 11, 16, 9, 35, tzinfo=UTC),
        "position_x": Decimal("0.42"),
        "position_y": Decimal("0.575"),
    },
    {
        "code": "CAM-03",
        "name": "CAM-03 Area Tengah B",
        "stream_url": "rtsp://10.20.1.13:554/stream1",
        "zone": "Area Tengah",
        "is_active": True,
        "is_online": True,
        "last_seen_at": datetime(2026, 11, 16, 9, 35, tzinfo=UTC),
        "position_x": Decimal("0.68"),
        "position_y": Decimal("0.575"),
    },
    {
        "code": "CAM-04",
        "name": "CAM-04 Blok Utara",
        "stream_url": "rtsp://10.20.1.14:554/stream1",
        "zone": "Blok Utara",
        "is_active": True,
        "is_online": True,
        "last_seen_at": datetime(2026, 11, 16, 9, 35, tzinfo=UTC),
        "position_x": Decimal("0.47"),
        "position_y": Decimal("0.19"),
    },
    {
        "code": "CAM-05",
        "name": "CAM-05 Blok Selatan",
        "stream_url": "rtsp://10.20.1.15:554/stream1",
        "zone": "Blok Selatan",
        "is_active": True,
        "is_online": False,
        "last_seen_at": datetime(2026, 11, 16, 7, 2, tzinfo=UTC),
        "position_x": Decimal("0.47"),
        "position_y": Decimal("0.757"),
    },
    {
        "code": "CAM-06",
        "name": "CAM-06 Gerbang Keluar",
        "stream_url": "rtsp://10.20.1.16:554/stream1",
        "zone": "Gerbang Keluar",
        "is_active": True,
        "is_online": True,
        "last_seen_at": datetime(2026, 11, 16, 9, 35, tzinfo=UTC),
        "position_x": Decimal("0.9"),
        "position_y": Decimal("0.849"),
    },
]


def validate_polygon(shape: list[list[float]]) -> None:
    """Validasi bentuk di boundary tulis, bukan di CHECK constraint DB."""
    if not isinstance(shape, list) or len(shape) < 3:
        raise ValueError("shape zona minimal 3 titik")
    for point in shape:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError("setiap titik shape harus [x, y]")
        x, y = point
        if not all(
            isinstance(value, (int, float)) and 0 <= value <= 1 for value in (x, y)
        ):
            raise ValueError("koordinat shape harus 0..1")


ADMIN_FULL_NAME = "Administrator"
ADMIN_POSITION = "Safety Officer"
ADMIN_SHIFT = "Shift 2"
ADMIN_LAST_LOGIN = datetime(2026, 11, 16, 0, 58, tzinfo=UTC)

VIEWER_FULL_NAME = "Viewer"
VIEWER_POSITION = "Safety Officer"
VIEWER_SHIFT = "Shift 2"


def _ensure_user(
    session: Session,
    *,
    username: str,
    password: str,
    role: str,
    full_name: str,
    position: str,
    shift: str,
    last_login_at: datetime | None,
) -> None:
    username = username.strip()
    existing = (
        session.execute(
            select(User)
            .where(username_key_sql(col(User.username)) == username_key(username))
            .with_for_update()
        )
        .scalars()
        .first()
    )
    if existing is None:
        session.add(
            User(
                username=username,
                password_hash=hash_password(password),
                full_name=full_name,
                role=role,
                position=position,
                shift=shift,
                is_active=True,
                last_login_at=last_login_at,
            )
        )
        return


def seed(session: Session) -> tuple[int, int, int]:
    settings.validate_seed()
    floor_id = session.scalar(
        select(col(Floor.id)).where(lower_equals(col(Floor.name), FLOOR["name"]))
    )
    floors_added = 0
    if floor_id is None:
        floor = Floor(**FLOOR)
        session.add(floor)
        session.flush()
        floor_id = floor.id
        floors_added = 1

    assert floor_id is not None

    zones_added = 0
    # Validate all polygons before flushing the new zones.
    with session.no_autoflush:
        for data in ZONES:
            validate_polygon(data["shape"])
            existing_id = session.scalar(
                select(col(Zone.id)).where(lower_equals(col(Zone.name), data["name"]))
            )
            if existing_id is not None:
                continue
            session.add(Zone(floor_id=floor_id, **data))
            zones_added += 1
    session.flush()

    _ensure_user(
        session,
        username=settings.ADMIN_USERNAME,
        password=settings.ADMIN_PASSWORD,
        role="admin",
        full_name=ADMIN_FULL_NAME,
        position=ADMIN_POSITION,
        shift=ADMIN_SHIFT,
        last_login_at=ADMIN_LAST_LOGIN,
    )
    _ensure_user(
        session,
        username=settings.VIEWER_USERNAME,
        password=settings.VIEWER_PASSWORD,
        role="viewer",
        full_name=VIEWER_FULL_NAME,
        position=VIEWER_POSITION,
        shift=VIEWER_SHIFT,
        last_login_at=None,
    )

    lock_camera_codes(session)

    cameras_added = 0
    for data in CAMERAS:
        existing_id = session.scalar(
            select(col(Camera.id)).where(lower_equals(col(Camera.code), data["code"]))
        )
        if existing_id is not None:
            continue
        zone_id = session.scalar(
            select(col(Zone.id)).where(lower_equals(col(Zone.name), data["zone"]))
        )
        if zone_id is None:
            raise RuntimeError(f"Zona '{data['zone']}' untuk {data['code']} tidak ada")
        name = data["name"].strip()
        existing_name = session.scalar(
            select(col(Camera.id)).where(lower_equals(col(Camera.name), name))
        )
        if existing_name is not None:
            print(f"Seed: kamera {name!r} sudah ada dengan kode berbeda; dilewati.")
            continue
        session.add(
            Camera(
                code=data["code"],
                name=name,
                stream_url=data["stream_url"],
                zone_id=zone_id,
                is_active=data["is_active"],
                is_online=data["is_online"],
                last_seen_at=data["last_seen_at"],
                position_x=data["position_x"],
                position_y=data["position_y"],
            )
        )
        cameras_added += 1

    session.commit()
    return floors_added, zones_added, cameras_added


def main() -> None:
    with Session(engine) as session:
        floors_added, zones_added, cameras_added = seed(session)
    print(
        f"Seed selesai: {floors_added} floor baru, {zones_added} zona baru, "
        f"{cameras_added} kamera baru."
    )


if __name__ == "__main__":
    main()

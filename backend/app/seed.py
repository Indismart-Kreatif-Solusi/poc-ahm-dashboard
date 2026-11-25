"""Seed master `floors` dan `zones`.

Idempoten: baris yang namanya sudah ada (case-insensitive, mengikuti
`uq_zones_name_lower`) dilewati, tidak ditimpa.
"""

from typing import TypedDict

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.database import engine
from app.models import Floor, Zone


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


FLOOR: FloorSeed = {
    "name": "Basement P1",
    "image_url": "https://cdn.ahm.local/maps/basement-p1.png",
    "image_width": 1201,
    "image_height": 1101,
    "sort_order": 0,
}

# Urutan mengikuti kontrak Z1 (GET /zones). `shape` = array titik [x, y]
# relatif 0-1 terhadap gambar denah, disalin dari mocks/map.json frontend.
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


def seed(session: Session) -> tuple[int, int]:
    """Insert floor + zona yang belum ada. Return (floor_baru, zona_baru)."""
    floor = (
        session.execute(
            select(Floor).where(func.lower(col(Floor.name)) == FLOOR["name"].lower())
        )
        .scalars()
        .first()
    )
    floors_added = 0
    if floor is None:
        floor = Floor(**FLOOR)
        session.add(floor)
        session.flush()
        floors_added = 1

    floor_id = floor.id
    assert floor_id is not None

    existing = set(session.execute(select(func.lower(col(Zone.name)))).scalars().all())
    zones_added = 0
    for data in ZONES:
        if data["name"].lower() in existing:
            continue
        session.add(Zone(floor_id=floor_id, **data))
        zones_added += 1

    session.commit()
    return floors_added, zones_added


def main() -> None:
    with Session(engine) as session:
        floors_added, zones_added = seed(session)
    print(f"Seed selesai: {floors_added} floor baru, {zones_added} zona baru.")


if __name__ == "__main__":
    main()

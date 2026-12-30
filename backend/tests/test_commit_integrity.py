"""Commit nyata: baris harus terlihat oleh session baru setelah service selesai."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.models import Camera, Floor, Zone
from app.services import master


def test_create_zone_commit_is_visible_to_new_session(engine):
    suffix = uuid.uuid4().hex[:8]
    zone_id = None
    floor_id = None
    try:
        with Session(engine) as writer:
            floor = Floor(name=f"Commit Floor {suffix}")
            writer.add(floor)
            writer.commit()
            writer.refresh(floor)
            floor_id = floor.id

            zone = master.create_zone(
                writer,
                name=f"Commit Zone {suffix}",
                type_="parking",
                capacity=1,
            )
            zone_id = zone["id"]

        with Session(engine) as reader:
            assert reader.get(Zone, zone_id) is not None
    finally:
        with Session(engine) as cleanup:
            if zone_id is not None:
                zone_row = cleanup.get(Zone, zone_id)
                if zone_row is not None:
                    cleanup.delete(zone_row)
            if floor_id is not None:
                floor_row = cleanup.get(Floor, floor_id)
                if floor_row is not None:
                    cleanup.delete(floor_row)
            cleanup.commit()


def test_concurrent_camera_creation_gets_unique_codes(engine):
    suffix = uuid.uuid4().hex[:8]
    floor_id = None
    zone_id = None
    try:
        with Session(engine) as writer:
            floor = Floor(name=f"Race Floor {suffix}")
            writer.add(floor)
            writer.commit()
            writer.refresh(floor)
            assert floor.id is not None
            floor_id = floor.id

            zone = Zone(
                floor_id=floor_id,
                name=f"Race Zone {suffix}",
                type="parking",
                capacity=1,
                sort_order=0,
            )
            writer.add(zone)
            writer.commit()
            writer.refresh(zone)
            assert zone.id is not None
            zone_id = zone.id

        race_zone_id = zone_id
        barrier = threading.Barrier(4)

        def create(index: int) -> str:
            with Session(engine) as session:
                barrier.wait()
                camera = master.create_camera(
                    session,
                    name=f"Race Camera {suffix} {index}",
                    stream_url="rtsp://race",
                    zone_id=race_zone_id,
                    is_active=True,
                )
                return camera["code"]

        with ThreadPoolExecutor(max_workers=4) as executor:
            codes = list(executor.map(create, range(4)))

        assert len(set(codes)) == 4
        with Session(engine) as reader:
            stored = set(
                reader.execute(
                    select(col(Camera.code)).where(col(Camera.zone_id) == race_zone_id)
                ).scalars().all()
            )
        assert stored == set(codes)
    finally:
        with Session(engine) as cleanup:
            if zone_id is not None:
                for camera in cleanup.execute(
                    select(Camera).where(col(Camera.zone_id) == zone_id)
                ).scalars().all():
                    cleanup.delete(camera)
                cleanup.commit()
                zone_row = cleanup.get(Zone, zone_id)
                if zone_row is not None:
                    cleanup.delete(zone_row)
                    cleanup.commit()
            if floor_id is not None:
                floor_row = cleanup.get(Floor, floor_id)
                if floor_row is not None:
                    cleanup.delete(floor_row)
                    cleanup.commit()

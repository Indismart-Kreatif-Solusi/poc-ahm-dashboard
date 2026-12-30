from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import Session
from sqlmodel import col
from starlette.responses import Response

from app.core.errors import AppError
from app.models import Camera, Floor, Zone
from app.routes import cameras as camera_routes
from app.routes import zones as zone_routes
from app.schemas.cameras import CameraUpdate, CameraWrite
from app.schemas.zones import ZoneWrite
from app.services import master

# Route handlers take the admin user from a dependency; these tests call them directly.
NO_USER: Any = None


@pytest.mark.parametrize("kind", ["zone", "camera"])
def test_stale_put_after_delete_returns_404(engine, kind):
    suffix = uuid4().hex
    with Session(engine, expire_on_commit=False) as setup:
        floor = Floor(name=f"floor-{suffix}")
        setup.add(floor)
        setup.flush()
        assert floor.id is not None
        zone = Zone(floor_id=floor.id, name=f"zone-{suffix}", type="parking", capacity=1)
        setup.add(zone)
        setup.flush()
        assert zone.id is not None
        camera = Camera(zone_id=zone.id, code=f"C-{suffix[:12]}", name=f"camera-{suffix}", stream_url="rtsp://cam")
        if kind == "camera":
            setup.add(camera)
            setup.flush()
            assert camera.id is not None
        floor_id, zone_id, camera_id = floor.id, zone.id, camera.id
        setup.commit()
    try:
        with Session(engine, expire_on_commit=False) as first, Session(engine) as second:
            model = Zone if kind == "zone" else Camera
            row_id = zone_id if kind == "zone" else camera_id
            stale = first.get(model, row_id)
            assert stale is not None and stale.id is not None
            second.delete(second.get(model, row_id))
            second.commit()
            with pytest.raises(AppError) as error:
                if kind == "zone":
                    master.update_zone(first, stale.id, name=f"zone-{suffix}", type_="parking", capacity=1)
                else:
                    master.update_camera(first, stale.id, name=f"camera-{suffix}", stream_url="rtsp://cam", zone_id=zone_id, is_active=True)
            assert error.value.status_code == 404
    finally:
        with Session(engine) as cleanup:
            for model, row_id in ((Camera, camera_id), (Zone, zone_id), (Floor, floor_id)):
                if row_id is not None and (row := cleanup.get(model, row_id)) is not None:
                    cleanup.delete(row)
                    cleanup.flush()
            cleanup.commit()


@pytest.mark.parametrize("kind", ["zone", "camera"])
def test_stale_put_replaces_all_fields_and_returns_own_result(engine, kind):
    suffix = uuid4().hex
    with Session(engine, expire_on_commit=False) as setup:
        floor = Floor(name=f"floor-{suffix}")
        setup.add(floor)
        setup.flush()
        assert floor.id is not None
        zone = Zone(floor_id=floor.id, name=f"zone-{suffix}", type="parking", capacity=1)
        setup.add(zone)
        setup.flush()
        assert zone.id is not None
        camera = Camera(zone_id=zone.id, code=f"C-{suffix[:12]}", name=f"camera-{suffix}", stream_url="rtsp://cam")
        if kind == "camera":
            setup.add(camera)
            setup.flush()
            assert camera.id is not None
        floor_id, zone_id, camera_id = floor.id, zone.id, camera.id
        setup.commit()
    try:
        with Session(engine, expire_on_commit=False) as first, Session(engine, expire_on_commit=False) as second:
            model = Zone if kind == "zone" else Camera
            row_id = zone_id if kind == "zone" else camera_id
            assert row_id is not None
            stale = first.get(model, row_id)
            assert stale is not None and stale.id is not None
            if kind == "zone":
                earlier = master.update_zone(second, row_id, name=f"other-{suffix}", type_="entry_access", capacity=2)
                later = master.update_zone(first, stale.id, name=f"zone-{suffix}", type_="parking", capacity=1)
                assert (earlier["type"], earlier["capacity"]) == ("entry_access", 2)
                assert (later["name"], later["type"], later["capacity"]) == (f"zone-{suffix}", "parking", 1)
            else:
                earlier = master.update_camera(second, row_id, name=f"other-{suffix}", stream_url="http://other", zone_id=zone_id, is_active=False)
                later = master.update_camera(first, stale.id, name=f"camera-{suffix}", stream_url="rtsp://cam", zone_id=zone_id, is_active=True)
                assert (earlier["stream_url"], earlier["is_active"]) == ("http://other", False)
                assert (later["name"], later["stream_url"], later["is_active"]) == (f"camera-{suffix}", "rtsp://cam", True)
        with Session(engine) as check:
            stored = check.get(model, row_id)
            assert stored is not None
            assert stored.name == later["name"]
            if kind == "zone":
                assert isinstance(stored, Zone)
                assert (stored.type, stored.capacity) == ("parking", 1)
            else:
                assert isinstance(stored, Camera)
                assert (stored.stream_url, stored.is_active) == ("rtsp://cam", True)
    finally:
        with Session(engine) as cleanup:
            for model, row_id in ((Camera, camera_id), (Zone, zone_id), (Floor, floor_id)):
                if row_id is not None and (row := cleanup.get(model, row_id)) is not None:
                    cleanup.delete(row)
                    cleanup.flush()
            cleanup.commit()


@pytest.fixture
def committed_master_rows(engine):
    suffix = uuid4().hex
    with Session(engine, expire_on_commit=False) as session:
        floor = Floor(name=f"floor-{suffix}")
        session.add(floor)
        session.flush()
        assert floor.id is not None
        zone = Zone(floor_id=floor.id, name=f"zone-{suffix}", type="parking", capacity=1)
        session.add(zone)
        session.flush()
        assert zone.id is not None
        camera = Camera(
            zone_id=zone.id, code=f"C-{suffix[:12]}", name=f"camera-{suffix}",
            stream_url="rtsp://cam",
        )
        session.add(camera)
        session.flush()
        assert camera.id is not None
        ids = floor.id, zone.id, camera.id
        session.commit()
    try:
        yield suffix, ids
    finally:
        with Session(engine) as session:
            # The name-conflict test may add another camera in this zone.
            for camera in session.query(Camera).filter(col(Camera.zone_id) == ids[1]).all():
                session.delete(camera)
            session.flush()
            for model, row_id in ((Zone, ids[1]), (Floor, ids[0])):
                row = session.get(model, row_id)
                if row is not None:
                    session.delete(row)
                    session.flush()
            session.commit()


def wait_for_blocked_backend(engine, pid):
    deadline = monotonic() + 5
    with engine.connect() as connection:
        while monotonic() < deadline:
            if connection.execute(
                text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"), {"pid": pid}
            ).scalar_one():
                return
            sleep(0.01)
    pytest.fail("second operation did not block on the first transaction")


@pytest.mark.parametrize("kind", ["zone", "camera"])
@pytest.mark.parametrize("first_op,second_op", [
    ("put", "put"), ("put", "delete"), ("noop", "delete"), ("delete", "put"),
    ("delete", "delete"),
])
def test_master_routes_serialize_overlapping_writes(
    engine, committed_master_rows, kind, first_op, second_op
):
    suffix, (_, zone_id, camera_id) = committed_master_rows
    # A zone referenced by a camera cannot be deleted; this test needs an empty zone.
    if kind == "zone":
        with Session(engine) as session:
            session.delete(session.get(Camera, camera_id))
            session.commit()
    locked = Event()
    release = Event()
    started = Event()
    backend = []

    class PausingSession(Session):
        def commit(self):
            self.flush()
            locked.set()
            if not release.wait(10):
                raise TimeoutError("first transaction was not released")
            super().commit()

    def operation(op, name, pause):
        session_class = PausingSession if pause else Session
        with session_class(engine, expire_on_commit=False) as session:
            pid = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
            if not pause:
                backend.append(pid)
                started.set()
            if op != "delete":
                original = op == "noop" or not pause
                if op == "noop":
                    name = f"{'zone' if kind == 'zone' else 'camera'}-{suffix}"
                if kind == "zone":
                    body = ZoneWrite(
                        name=name, type="parking" if original else "entry_access",
                        capacity=1 if original else 2,
                    )
                    return zone_routes.update_zone(zone_id, body, session, NO_USER)
                body = CameraUpdate(
                    name=name, stream_url="rtsp://cam" if original else "http://new",
                    zone_id=zone_id, is_active=original,
                )
                return camera_routes.update_camera(camera_id, body, session, NO_USER)
            if kind == "zone":
                return zone_routes.delete_zone(zone_id, session, NO_USER)
            return camera_routes.delete_camera(camera_id, session, NO_USER)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(operation, first_op, f"first-{suffix}", True)
        try:
            assert locked.wait(5), "first operation did not reach commit"
            second = pool.submit(operation, second_op, f"second-{suffix}", False)
            assert started.wait(5), "second operation did not start"
            wait_for_blocked_backend(engine, backend[0])
        finally:
            release.set()
        first_result = first.result(timeout=10)
        if first_op != "delete":
            assert isinstance(first_result, dict)
            expected_name = (
                f"{'zone' if kind == 'zone' else 'camera'}-{suffix}"
                if first_op == "noop" else f"first-{suffix}"
            )
            if kind == "zone":
                assert first_result["data"] == {
                    "id": zone_id, "name": expected_name,
                    "type": "parking" if first_op == "noop" else "entry_access",
                    "type_label": "Parkir" if first_op == "noop" else "Akses masuk",
                    "capacity": 1 if first_op == "noop" else 2,
                }
            else:
                assert first_result["data"] == {
                    "id": camera_id, "code": f"C-{suffix[:12]}", "name": expected_name,
                    "stream_url": "rtsp://cam" if first_op == "noop" else "http://new",
                    "is_active": first_op == "noop", "status": "offline", "last_seen_at": None,
                    "zone": {"id": zone_id, "name": f"zone-{suffix}", "type": "parking", "type_label": "Parkir"},
                }
        else:
            assert isinstance(first_result, Response)
            assert first_result.status_code == 204
        if first_op == "delete":
            with pytest.raises(AppError) as error:
                second.result(timeout=10)
            assert error.value.status_code == 404
        else:
            second_result = second.result(timeout=10)
            if second_op == "put":
                assert isinstance(second_result, dict)
                if kind == "zone":
                    assert second_result["data"] == {
                        "id": zone_id, "name": f"second-{suffix}", "type": "parking",
                        "type_label": "Parkir", "capacity": 1,
                    }
                else:
                    assert second_result["data"] == {
                        "id": camera_id, "code": f"C-{suffix[:12]}", "name": f"second-{suffix}",
                        "stream_url": "rtsp://cam", "is_active": True, "status": "offline",
                        "last_seen_at": None,
                        "zone": {"id": zone_id, "name": f"zone-{suffix}", "type": "parking", "type_label": "Parkir"},
                    }
                with Session(engine) as check:
                    stored = check.get(Zone if kind == "zone" else Camera, zone_id if kind == "zone" else camera_id)
                    assert stored is not None
                    assert stored.name == f"second-{suffix}"
                    if kind == "zone":
                        assert isinstance(stored, Zone)
                        assert (stored.type, stored.capacity) == ("parking", 1)
                    else:
                        assert isinstance(stored, Camera)
                        assert (stored.stream_url, stored.is_active, stored.zone_id) == ("rtsp://cam", True, zone_id)
            else:
                assert isinstance(second_result, Response)
                assert second_result.status_code == 204


def test_camera_create_does_not_deadlock_with_put_name_conflict(engine, committed_master_rows):
    suffix, (_, zone_id, camera_id) = committed_master_rows
    zone_locked = Event()
    release = Event()
    name = f"shared-{suffix}"

    def put():
        with Session(engine, expire_on_commit=False) as session:
            connection = session.connection()

            def pause_after_zone_lock(conn, cursor, statement, parameters, context, executemany):
                if "FROM zones" in statement and ("FOR KEY SHARE" in statement or "FOR UPDATE" in statement):
                    zone_locked.set()
                    if not release.wait(10):
                        raise TimeoutError("camera PUT was not released")

            event.listen(connection, "after_cursor_execute", pause_after_zone_lock)
            return camera_routes.update_camera(
                camera_id, CameraUpdate(name=name, stream_url="rtsp://cam", zone_id=zone_id),
                session, NO_USER,
            )

    def post():
        with Session(engine, expire_on_commit=False) as session:
            return camera_routes.create_camera(
                CameraWrite(name=name, stream_url="rtsp://cam", zone_id=zone_id),
                session, NO_USER,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        put_future = pool.submit(put)
        try:
            assert zone_locked.wait(5), "PUT did not acquire its zone lock"
            post_result = pool.submit(post).result(timeout=5)
            assert post_result["data"]["name"] == name
        finally:
            release.set()
        with pytest.raises(AppError) as error:
            put_future.result(timeout=10)
        assert error.value.status_code == 409


@pytest.mark.parametrize("kind", ["zone", "camera"])
@pytest.mark.parametrize("mutation", ["update", "delete"])
def test_create_response_is_own_insert_after_later_write(
    engine, committed_master_rows, kind, mutation
):
    suffix, (_, zone_id, _) = committed_master_rows
    committed = Event()
    release = Event()
    name = f"created-{suffix}"

    class PauseAfterCommit(Session):
        def commit(self):
            super().commit()
            committed.set()
            if not release.wait(10):
                raise TimeoutError("create response was not released")

    def create():
        with PauseAfterCommit(engine, expire_on_commit=False) as session:
            if kind == "zone":
                return zone_routes.create_zone(
                    ZoneWrite(name=name, type="parking", capacity=2), session, NO_USER
                )
            return camera_routes.create_camera(
                CameraWrite(name=name, stream_url="rtsp://created", zone_id=zone_id),
                session, NO_USER,
            )

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(create)
            try:
                assert committed.wait(5), "create did not commit"
                with Session(engine) as session:
                    model = Zone if kind == "zone" else Camera
                    row = session.query(model).filter(col(model.name) == name).one()
                    row_id = row.id
                    if mutation == "delete":
                        session.delete(row)
                    else:
                        row.name = f"changed-{suffix}"
                    session.commit()
            finally:
                release.set()
            response = future.result(timeout=10)
        assert response["data"]["id"] == row_id
        assert response["data"]["name"] == name
        if kind == "zone":
            assert response["data"]["capacity"] == 2
        else:
            assert response["data"]["stream_url"] == "rtsp://created"
            assert response["data"]["zone"]["id"] == zone_id
    finally:
        if kind == "zone":
            with Session(engine) as session:
                for row in session.query(Zone).filter(
                    col(Zone.name).in_([name, f"changed-{suffix}"])
                ).all():
                    session.delete(row)
                session.commit()


@pytest.mark.parametrize("first_op", ["create", "delete"])
def test_camera_create_and_zone_delete_serialize(engine, committed_master_rows, first_op):
    suffix, (_, zone_id, camera_id) = committed_master_rows
    with Session(engine) as session:
        session.delete(session.get(Camera, camera_id))
        session.commit()
    locked = Event()
    release = Event()
    started = Event()
    backend = []

    class PauseBeforeCommit(Session):
        def commit(self):
            self.flush()
            locked.set()
            if not release.wait(10):
                raise TimeoutError("first operation was not released")
            super().commit()

    def operation(op, pause):
        session_class = PauseBeforeCommit if pause else Session
        with session_class(engine, expire_on_commit=False) as session:
            pid = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
            if not pause:
                backend.append(pid)
                started.set()
            if op == "create":
                return camera_routes.create_camera(
                    CameraWrite(name=f"created-{suffix}", stream_url="rtsp://cam", zone_id=zone_id),
                    session, NO_USER,
                )
            return zone_routes.delete_zone(zone_id, session, NO_USER)

    second_op = "delete" if first_op == "create" else "create"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(operation, first_op, True)
        try:
            assert locked.wait(5), "first operation did not reach commit"
            second = pool.submit(operation, second_op, False)
            assert started.wait(5), "second operation did not start"
            wait_for_blocked_backend(engine, backend[0])
        finally:
            release.set()
        first_result = first.result(timeout=10)
        if first_op == "create":
            assert isinstance(first_result, dict)
            assert first_result["data"]["name"] == f"created-{suffix}"
        else:
            assert isinstance(first_result, Response)
            assert first_result.status_code == 204
        with pytest.raises(AppError) as error:
            second.result(timeout=10)
        assert error.value.status_code == (409 if first_op == "create" else 400)

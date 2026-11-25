"""Shared fixtures: disposable PostgreSQL database, client, and row factories."""

import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import get_session
from app.main import app
from app.models import Camera, Detection, Floor, Zone

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _test_database_url() -> str:
    override = os.environ.get("TEST_DATABASE_URL")
    if override:
        return override
    url = make_url(settings.DATABASE_URL)
    name = url.database or "ahm_dashboard"
    if not name.endswith("_test"):
        name = f"{name}_test"
    return url.set(database=name).render_as_string(hide_password=False)


TEST_DATABASE_URL = _test_database_url()


def _recreate_database(url_string: str) -> None:
    url = make_url(url_string)
    name = url.database or ""
    if not name.endswith("_test") or not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise RuntimeError(f"refusing to recreate non-test database {name!r}")

    admin = create_engine(
        url.set(database="template1"),
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
    )
    try:
        with admin.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            connection.exec_driver_sql(f'CREATE DATABASE "{name}"')
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    _recreate_database(TEST_DATABASE_URL)
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        check=True,
    )
    engine = create_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def _use_test_database(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep code paths that bypass `get_session` (e.g. /health) off the dev DB."""
    monkeypatch.setattr("app.main.engine", engine)


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with engine.connect() as connection:
        outer = connection.begin()
        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def client_factory(session: Session) -> Iterator[Callable[..., TestClient]]:
    """Build TestClients bound to the test session; closed after the test."""
    started: list[TestClient] = []

    def make(**kwargs) -> TestClient:
        def override_get_session() -> Iterator[Session]:
            yield session

        app.dependency_overrides[get_session] = override_get_session
        test_client = TestClient(app, **kwargs)
        test_client.__enter__()
        started.append(test_client)
        return test_client

    try:
        yield make
    finally:
        for test_client in started:
            test_client.__exit__(None, None, None)
        app.dependency_overrides.clear()


@pytest.fixture
def client(client_factory: Callable[..., TestClient]) -> TestClient:
    return client_factory()


@pytest.fixture
def floor(session: Session) -> Floor:
    row = Floor(name="Lantai 1")
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@pytest.fixture
def zone_factory(session: Session, floor: Floor) -> Callable[..., Zone]:
    created = 0

    def make(**overrides) -> Zone:
        nonlocal created
        created += 1
        values = {
            "floor_id": floor.id,
            "name": f"Zona {created}",
            "type": "parking",
            "capacity": 10,
            "sort_order": created,
            "is_active": True,
        }
        values.update(overrides)
        zone = Zone(**values)
        session.add(zone)
        session.commit()
        session.refresh(zone)
        return zone

    return make


@pytest.fixture
def camera_factory(session: Session) -> Callable[..., Camera]:
    created = 0

    def make(zone: Zone, **overrides) -> Camera:
        nonlocal created
        created += 1
        values = {
            "zone_id": zone.id,
            "code": f"CAM-{created:02d}",
            "name": f"Kamera {created}",
            "stream_url": "rtsp://camera.local/stream",
            "is_active": True,
            "is_online": False,
        }
        values.update(overrides)
        camera = Camera(**values)
        session.add(camera)
        session.commit()
        session.refresh(camera)
        return camera

    return make


@pytest.fixture
def detection_factory(session: Session) -> Callable[..., Detection]:
    def make(zone: Zone, camera: Camera, **overrides) -> Detection:
        values = {
            "kind": "people_flow",
            "detected_at": datetime(2026, 1, 1, tzinfo=UTC),
            "zone_id": zone.id,
            "camera_id": camera.id,
            "direction": "IN",
            "violation_type": None,
            "snapshot_key": None,
            "thumbnail_key": None,
        }
        values.update(overrides)
        detection = Detection(**values)
        session.add(detection)
        session.commit()
        session.refresh(detection)
        return detection

    return make

"""Shared fixtures: disposable PostgreSQL database, client, and row factories."""

import json
import os
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pydantic_settings import BaseSettings
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool


# Only the module-level app settings need dummy values. Other Settings instances
# can still test the real environment and dotenv sources.
def _init_test_settings(instance: BaseSettings) -> None:
    BaseModel.__init__(
        instance,
        POSTGRES_USER="pytest",
        POSTGRES_PASSWORD="unused",
        POSTGRES_DB="unverified_test",
        POSTGRES_HOST="unverified.invalid",
        POSTGRES_PORT=1,
        JWT_SECRET="pytest-only-jwt-secret-not-for-production",
        ADMIN_USERNAME="admin",
        ADMIN_PASSWORD="pytest-only-admin-password",
        VIEWER_USERNAME="viewer",
        VIEWER_PASSWORD="pytest-only-viewer-password",
        DETECTION_MEDIA_BASE_URL="https://media.example.test/snapshots/",
    )


if "app.config" in sys.modules:
    raise RuntimeError("The test harness must load before application settings")
with pytest.MonkeyPatch.context() as import_patch:
    import_patch.setattr(BaseSettings, "__init__", _init_test_settings)
    from app.config import settings

from app.database import create_database_engine, get_session
from app.database import engine as _unverified_engine


@event.listens_for(_unverified_engine, "do_connect")
def _deny_unverified_database(*_args):
    raise RuntimeError("Database access requires a verified disposable target via the engine fixture")

# Direct Psycopg consumers bypass SQLAlchemy's do_connect event.
_unverified_engine.dialect.create_connect_args = _deny_unverified_database


from app.core import ratelimit
from app.core.security import hash_password
from app.main import app
from app.models import Camera, Detection, Floor, User, Zone
from app.services.auth import login

_TEST_COMPONENTS = ("USER", "PASSWORD", "DB", "HOST", "PORT")
BACKEND_DIR = Path(__file__).resolve().parents[1]
_PASSWORD_HASH = hash_password("secret")
_TURKISH_ICU_DDL = " ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'"


def _connection_values() -> dict[str, str]:
    if os.environ.get("TEST_DATABASE_DISPOSABLE") != "1":
        raise RuntimeError("Set TEST_DATABASE_DISPOSABLE=1 for a dedicated disposable database")
    values = {}
    for component in _TEST_COMPONENTS:
        value = os.environ.get(f"TEST_POSTGRES_{component}")
        if not value:
            raise RuntimeError(f"TEST_POSTGRES_{component} must be explicitly set")
        values[component] = value
    if not values["DB"].endswith("_test"):
        raise RuntimeError("TEST_POSTGRES_DB must end in _test")
    if values["HOST"] != "127.0.0.1":
        raise RuntimeError("TEST_POSTGRES_HOST must be 127.0.0.1")
    try:
        port = int(values["PORT"])
    except ValueError:
        port = 0
    if not 1 <= port <= 65535 or str(port) != values["PORT"]:
        raise RuntimeError("TEST_POSTGRES_PORT must be a port number from 1 to 65535")
    return values


def _local_docker_host() -> str:
    host = os.environ.get("DOCKER_HOST")
    context = os.environ.get("DOCKER_CONTEXT")
    if not host:
        if not context:
            context = subprocess.run(
                ["docker", "context", "show"], capture_output=True, text=True, check=True
            ).stdout.strip()
        host = subprocess.run(
            ["docker", "context", "inspect", context, "--format", "{{.Endpoints.docker.Host}}"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    parsed = urlsplit(host)
    if parsed.scheme != "unix" or parsed.netloc or not parsed.path.startswith("/") or parsed.query or parsed.fragment:
        raise RuntimeError("Tests require a trusted local Docker Unix socket, not a remote daemon")
    return host


def _validate_test_container(info: dict, values: dict[str, str]) -> None:
    """Reject anything except the explicitly identified, tmpfs-backed test container."""
    token = os.environ.get("TEST_CONTAINER_TOKEN")
    container_id = os.environ.get("TEST_CONTAINER_ID", "")
    if not token or not container_id or not info.get("Id", "").startswith(container_id):
        raise RuntimeError("TEST_CONTAINER_ID and TEST_CONTAINER_TOKEN must identify the test container")
    config = info.get("Config") or {}
    host = info.get("HostConfig") or {}
    if (config.get("Labels") or {}).get("ahm.disposable-test") != token:
        raise RuntimeError("Test container label does not match TEST_CONTAINER_TOKEN")
    if config.get("Image") != "postgres:16-alpine" or not (info.get("State") or {}).get("Running"):
        raise RuntimeError("Test container must be a running PostgreSQL 16 disposable service")
    if "/var/lib/postgresql/data" not in (host.get("Tmpfs") or {}):
        raise RuntimeError("Test PostgreSQL data directory must use tmpfs")
    bindings = ((info.get("NetworkSettings") or {}).get("Ports") or {}).get("5432/tcp") or []
    if bindings != [{"HostIp": "127.0.0.1", "HostPort": values["PORT"]}]:
        raise RuntimeError("Test PostgreSQL port does not match the container's loopback binding")
    expected = {f"POSTGRES_{key}={values[key]}" for key in ("USER", "PASSWORD", "DB")}
    expected.add("PGDATA=/var/lib/postgresql/data")
    if not expected.issubset(set(config.get("Env") or [])):
        raise RuntimeError("Test PostgreSQL credentials do not match the container")


def _create_test_database(admin: Engine, *, locale: object) -> URL:
    name = f"run_{uuid.uuid4().hex}_test"
    if locale is True:  # Existing C/UTF8 fixture variant.
        locale_ddl = " ENCODING 'UTF8' LOCALE_PROVIDER libc LC_COLLATE 'C' LC_CTYPE 'C'"
    elif locale == "tr_icu":
        locale_ddl = _TURKISH_ICU_DDL
    else:
        locale_ddl = ""
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0{locale_ddl}')
    return admin.url.set(database=name)


def _migrate_test_database(connection_env: dict[str, str], workdir: Path) -> None:
    # Use an empty working directory so the migration process can't load a demo .env.
    script = """
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

backend = Path(sys.argv[1])
config = Config(str(backend / "alembic.ini"))
config.set_main_option("script_location", str(backend / "alembic"))
command.upgrade(config, "head")
if sys.argv[2] == "1":
    command.check(config)
"""
    subprocess.run(
        [sys.executable, "-c", script, str(BACKEND_DIR), os.environ.get("TEST_ALEMBIC_CHECK", "")],
        cwd=workdir,
        env={"PYTHONPATH": str(BACKEND_DIR), **connection_env},
        check=True,
    )


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory, request: pytest.FixtureRequest) -> Iterator[Engine]:
    values = _connection_values()
    container_id = os.environ.get("TEST_CONTAINER_ID", "")
    if not container_id or not os.environ.get("TEST_CONTAINER_TOKEN"):
        raise RuntimeError("Set TEST_CONTAINER_ID and TEST_CONTAINER_TOKEN for the fresh test container")
    with pytest.MonkeyPatch.context() as app_env:
        # libpq reads the actual process environment at connection time.
        for key in list(os.environ):
            if key.upper().startswith(("PG", "POSTGRES_")):
                app_env.delenv(key)
        docker_env = {
            key: value for key, value in os.environ.items()
            if key not in ("DOCKER_CONTEXT", "DOCKER_HOST")
        }
        result = subprocess.run(
            ["docker", "--host", _local_docker_host(), "inspect", "--type", "container", container_id],
            capture_output=True, text=True, check=True,
            env=docker_env,
        )
        _validate_test_container(json.loads(result.stdout)[0], values)

        port = int(values["PORT"])
        admin_url = settings.database_url.set(
            username=values["USER"],
            password=values["PASSWORD"],
            database=values["DB"],
            host=values["HOST"],
            port=port,
        )
        admin = create_engine(admin_url, poolclass=NullPool)
        try:
            test_url = _create_test_database(admin, locale=getattr(request, "param", False))
        finally:
            admin.dispose()

        assert test_url.database is not None
        connection_env = {f"POSTGRES_{key}": value for key, value in values.items()}
        connection_env["POSTGRES_DB"] = test_url.database
        _migrate_test_database(connection_env, tmp_path_factory.mktemp("alembic"))

        for key, value in connection_env.items():
            app_env.setenv(key, value)
            app_env.setattr(settings, key, port if key == "POSTGRES_PORT" else value)
        test_engine = create_database_engine(test_url, poolclass=NullPool)
        try:
            # Resolve seed while it still imports the guarded app.database.engine.
            app_env.setattr("app.seed.engine", test_engine)
            app_env.setattr("app.database.engine", test_engine)
            app_env.setattr("app.main.engine", test_engine)
            yield test_engine
        finally:
            test_engine.dispose()


@pytest.fixture(autouse=True)
def _reset_ratelimit() -> None:
    ratelimit.reset()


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
def client_factory(session: Session, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., TestClient]]:
    """Build TestClients bound to the test session; closed after the test."""
    monkeypatch.setattr("app.main.engine", engine)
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


@pytest.fixture
def user_factory(session: Session) -> Callable[..., User]:
    created = 0

    def make(**overrides) -> User:
        nonlocal created
        created += 1
        values = {
            "username": f"user{created}",
            "password_hash": _PASSWORD_HASH,
            "full_name": "User Test",
            "role": "admin",
            "position": "Safety Officer",
            "shift": "Shift 2",
            "is_active": True,
        }
        values.update(overrides)
        user = User(**values)
        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    return make


@pytest.fixture
def authed_client_factory(
    client_factory: Callable[..., TestClient],
    user_factory: Callable[..., User],
    session: Session,
) -> Callable[..., TestClient]:
    """Build TestClients that send a valid Bearer token for a fresh user."""

    def make(role: str = "admin", **kwargs) -> TestClient:
        user = user_factory(role=role)
        token = login(session, user.username, "secret")["access_token"]
        return client_factory(headers={"Authorization": f"Bearer {token}"}, **kwargs)

    return make


@pytest.fixture
def admin_client(authed_client_factory: Callable[..., TestClient]) -> TestClient:
    return authed_client_factory("admin")


@pytest.fixture
def viewer_client(authed_client_factory: Callable[..., TestClient]) -> TestClient:
    return authed_client_factory("viewer")

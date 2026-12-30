"""Shared committed-connection and clock helpers for the C6 tests.

The shared ``session``/``admin_client`` fixtures only release a savepoint, so
their writes never reach a real commit and PostgreSQL never emits ``NOTIFY``.
Everything here owns its connection, commits explicitly, and removes what it
created in ``finally``.
"""

import os
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Connection, Engine
from sqlalchemy.pool import NullPool

from app.core.security import create_access_token, decode_token

BACKEND_DIR = Path(__file__).resolve().parents[1]
CHANNEL = "c6_event_counts_changed"
WRITER_GROUP = "ahm_detection_writer"
GRANT_SCRIPT = BACKEND_DIR / "scripts" / "grant_detection_writer.sql"


@contextmanager
def committed(engine: Engine) -> Iterator[Connection]:
    """Yield a connection whose writes only become visible on explicit commit."""
    connection = engine.connect()
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


class Clock:
    """Injected wall clock so refresh and expiry are deterministic."""

    def __init__(self, value: datetime) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def set_camera_online(engine: Engine, camera_id: int) -> None:
    with committed(engine) as connection:
        connection.exec_driver_sql(
            "UPDATE cameras SET is_online = true WHERE id = %s", (camera_id,)
        )
        connection.commit()


@dataclass
class Auth:
    """A committed user/auth-session pair and its access token.

    The shared ``session`` fixture only releases a savepoint, so a recheck on a
    fresh connection would never see those rows. This helper commits the user
    and session through their own connection and removes both in ``finally``.
    """

    _engine: Engine
    user_id: int
    session_id: uuid.UUID
    token: str
    payload: dict

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def revoke(self) -> None:
        self._update(
            "UPDATE auth_sessions SET revoked_at = now() WHERE id = %s",
            (self.session_id,),
        )

    def deactivate(self) -> None:
        self._update(
            "UPDATE users SET is_active = false WHERE id = %s", (self.user_id,)
        )

    def _update(self, statement: str, params: tuple) -> None:
        with committed(self._engine) as connection:
            connection.exec_driver_sql(statement, params)
            connection.commit()


@contextmanager
def committed_auth(
    engine: Engine,
    *,
    role: str = "viewer",
    is_active: bool = True,
    expires_in: timedelta = timedelta(hours=1),
) -> Iterator[Auth]:
    """Create a committed user + auth session and yield its bearer token."""
    tag = uuid.uuid4().hex[:12]
    session_id = uuid.uuid4()
    expires_at = datetime.now(UTC) + expires_in
    with committed(engine) as connection:
        user_id = connection.exec_driver_sql(
            "INSERT INTO users (username, password_hash, full_name, role, "
            "position, shift, is_active) "
            "VALUES (%s, 'unused', 'C6 Auth', %s, 'Safety Officer', 'Shift 1', %s) "
            "RETURNING id",
            (f"c6_auth_{tag}", role, is_active),
        ).scalar_one()
        connection.exec_driver_sql(
            "INSERT INTO auth_sessions (id, user_id, expires_at) VALUES (%s, %s, %s)",
            (session_id, user_id, expires_at),
        )
        connection.commit()
    token, _ = create_access_token(user_id, session_id, expires_at)
    auth = Auth(engine, user_id, session_id, token, decode_token(token, "access"))
    try:
        yield auth
    finally:
        with committed(engine) as connection:
            connection.exec_driver_sql(
                "DELETE FROM refresh_tokens WHERE user_id = %s", (user_id,)
            )
            connection.exec_driver_sql(
                "DELETE FROM auth_sessions WHERE id = %s", (session_id,)
            )
            connection.exec_driver_sql("DELETE FROM users WHERE id = %s", (user_id,))
            connection.commit()


class Master:
    """Committed floor/zone/camera rows owned by one test.

    ``cleanup`` removes detections, cameras, zones, and the floor in FK-safe
    order, so the shared test database is left exactly as it was found.
    """

    def __init__(
        self,
        engine: Engine,
        tag: str,
        floor_id: int,
        zone_id: int,
        camera_id: int,
    ) -> None:
        self._engine = engine
        self._tag = tag
        self._zone_ids = [zone_id]
        self.floor_id = floor_id
        self.zone_id = zone_id
        self.camera_id = camera_id

    @property
    def params(self) -> dict[str, int]:
        return {"zone_id": self.zone_id, "camera_id": self.camera_id}

    def add_zone(self) -> int:
        with committed(self._engine) as connection:
            zone_id = connection.exec_driver_sql(
                "INSERT INTO zones (floor_id, name, type, capacity, sort_order) "
                "VALUES (%s, %s, 'parking', 10, 2) RETURNING id",
                (self.floor_id, f"Zona Lain {self._tag}"),
            ).scalar_one()
            connection.commit()
        self._zone_ids.append(zone_id)
        return zone_id

    def cleanup(self) -> None:
        with committed(self._engine) as connection:
            connection.exec_driver_sql(
                "DELETE FROM detections WHERE zone_id = ANY(%s) "
                "OR camera_id IN (SELECT id FROM cameras WHERE zone_id = ANY(%s))",
                (self._zone_ids, self._zone_ids),
            )
            connection.exec_driver_sql(
                "DELETE FROM cameras WHERE zone_id = ANY(%s)", (self._zone_ids,)
            )
            connection.exec_driver_sql(
                "DELETE FROM zones WHERE id = ANY(%s)", (self._zone_ids,)
            )
            connection.exec_driver_sql(
                "DELETE FROM floors WHERE id = %s", (self.floor_id,)
            )
            connection.commit()


@contextmanager
def master_rows(engine: Engine) -> Iterator[Master]:
    """Create committed master rows and guarantee their removal afterwards."""
    tag = uuid.uuid4().hex[:8]
    with committed(engine) as connection:
        floor_id = connection.exec_driver_sql(
            "INSERT INTO floors (name) VALUES (%s) RETURNING id",
            (f"Lantai C6 {tag}",),
        ).scalar_one()
        zone_id = connection.exec_driver_sql(
            "INSERT INTO zones (floor_id, name, type, capacity, sort_order) "
            "VALUES (%s, %s, 'parking', 10, 1) RETURNING id",
            (floor_id, f"Zona C6 {tag}"),
        ).scalar_one()
        camera_id = connection.exec_driver_sql(
            "INSERT INTO cameras (zone_id, code, name, stream_url, is_online) "
            "VALUES (%s, %s, %s, 'rtsp://camera.local/c6', false) RETURNING id",
            (zone_id, f"CAM-{tag}", f"Kamera C6 {tag}"),
        ).scalar_one()
        connection.commit()
    master = Master(engine, tag, floor_id, zone_id, camera_id)
    try:
        yield master
    finally:
        master.cleanup()


class Listener:
    """A committed, autocommit LISTEN session on a dedicated connection."""

    def __init__(self, engine: Engine, channel: str = CHANNEL) -> None:
        self._connection = engine.connect().execution_options(
            isolation_level="AUTOCOMMIT"
        )
        self._connection.exec_driver_sql(f'LISTEN "{channel}"')
        driver = self._connection.connection.driver_connection
        if driver is None:
            raise RuntimeError("LISTEN connection has no DBAPI driver connection")
        self._driver = driver
        listening = self._connection.exec_driver_sql(
            "SELECT pg_listening_channels()"
        ).scalar()
        if listening != channel:
            raise RuntimeError(f"LISTEN did not take effect (got {listening!r})")

    def wait(self, timeout: float = 2.0):
        """Return the next notification, or ``None`` if none arrives in time."""
        return next(self._driver.notifies(timeout=timeout, stop_after=1), None)

    def drain(self) -> list:
        """Consume and return every notification already queued."""
        drained = []
        while True:
            note = next(self._driver.notifies(timeout=0.05), None)
            if note is None:
                return drained
            drained.append(note)

    def close(self) -> None:
        self._connection.close()


@contextmanager
def listener(engine: Engine, channel: str = CHANNEL) -> Iterator[Listener]:
    listening = Listener(engine, channel)
    try:
        yield listening
    finally:
        listening.close()


@contextmanager
def second_database(engine: Engine, *, turkish_icu: bool = False) -> Iterator[URL]:
    """Create a disposable database the main test database never touches."""
    from conftest import _TURKISH_ICU_DDL

    locale_ddl = _TURKISH_ICU_DDL if turkish_icu else ""
    name = f"c6_{uuid.uuid4().hex}_test"
    admin = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        admin.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0{locale_ddl}')
    finally:
        admin.close()
    try:
        yield engine.url.set(database=name)
    finally:
        admin = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            admin.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        finally:
            admin.close()


def disposable_engine(url: URL) -> Engine:
    return create_engine(url, poolclass=NullPool)


def alembic_process(url: URL, action: str, revision: str) -> None:
    """Run Alembic against ``url`` in a subprocess.

    ``alembic/env.py`` reads the global ``settings``, so an in-process call
    could migrate or downgrade the main test database instead.
    """
    script = (
        "import sys\n"
        "from alembic import command\n"
        "from alembic.config import Config\n"
        "config = Config(sys.argv[1])\n"
        "config.set_main_option('script_location', sys.argv[2])\n"
        "getattr(command, sys.argv[3])(config, sys.argv[4])\n"
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(BACKEND_DIR),
        "POSTGRES_USER": url.username,
        "POSTGRES_PASSWORD": url.password,
        "POSTGRES_DB": url.database,
        "POSTGRES_HOST": url.host,
        "POSTGRES_PORT": str(url.port),
    }
    with tempfile.TemporaryDirectory() as workdir:
        subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(BACKEND_DIR / "alembic.ini"),
                str(BACKEND_DIR / "alembic"),
                action,
                revision,
            ],
            cwd=workdir,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )


def _drop_role(connection: Connection, role: str) -> None:
    exists = connection.exec_driver_sql(
        "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
    ).scalar()
    if exists:
        connection.exec_driver_sql(f'DROP OWNED BY "{role}"')
        connection.exec_driver_sql(f'DROP ROLE "{role}"')


@contextmanager
def writer_role(engine: Engine) -> Iterator[URL]:
    """Create the group + a unique login, apply the DBA grant script, clean up.

    The fixed group may belong to the DBA; it is dropped only when this helper
    created it. The unique login role is always dropped.
    """
    login = f"c6_writer_{uuid.uuid4().hex[:12]}"
    password = uuid.uuid4().hex
    group_exists: bool | None = None
    admin = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        group_exists = (
            admin.exec_driver_sql(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (WRITER_GROUP,)
            ).scalar()
            is not None
        )
        if not group_exists:
            admin.exec_driver_sql(f'CREATE ROLE "{WRITER_GROUP}" NOLOGIN')
        admin.exec_driver_sql(f"CREATE ROLE \"{login}\" LOGIN PASSWORD '{password}'")
        admin.exec_driver_sql(f'GRANT "{WRITER_GROUP}" TO "{login}"')
        admin.exec_driver_sql(GRANT_SCRIPT.read_text(encoding="utf-8"))
        yield engine.url.set(username=login, password=password)
    finally:
        try:
            _drop_role(admin, login)
            if group_exists is False:
                _drop_role(admin, WRITER_GROUP)
        finally:
            admin.close()

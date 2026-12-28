import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, settings
from app.main import app

BASE = {
    "POSTGRES_USER": "u",
    "POSTGRES_PASSWORD": "p",
    "POSTGRES_DB": "db",
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": 5432,
    "JWT_SECRET": "x" * 32,
    "JWT_ALGORITHM": "HS256",
    "ACCESS_TOKEN_EXPIRE_SECONDS": 3600,
}

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _settings(**overrides) -> Settings:
    return Settings(_env_file=None, **{**BASE, **overrides})  # pyright: ignore[reportCallIssue]


def _run_app_python(cwd: Path, *args: str, **overrides: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=cwd,
        env={
            **{key: str(value) for key, value in BASE.items()},
            "POSTGRES_HOST": "127.0.0.1",
            "POSTGRES_PORT": "1",
            "PYTHONPATH": str(BACKEND_DIR),
            **overrides,
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


@pytest.mark.parametrize(
    "shift", [None, ("", ""), ("19:00", "07:00")], ids=["unset", "blank", "configured"]
)
def test_api_import_does_not_require_bootstrap_credentials(tmp_path, shift):
    shift_env = (
        dict(zip(("VIOLATIONS_NIGHT_SHIFT_START", "VIOLATIONS_NIGHT_SHIFT_END"), shift, strict=True))
        if shift is not None
        else {}
    )
    result = _run_app_python(
        tmp_path,
        "-c",
        (
            "from unittest.mock import patch\n"
            "from fastapi.testclient import TestClient\n"
            "blocked = AssertionError('API startup connected to PostgreSQL')\n"
            "with patch('psycopg.connect', side_effect=blocked), "
            "patch('psycopg.Connection.connect', side_effect=blocked), "
            "patch('psycopg.AsyncConnection.connect', side_effect=blocked):\n"
            "    from app.main import app\n"
            "    with TestClient(app):\n"
            "        pass\n"
        ),
        DETECTION_MEDIA_BASE_URL="https://media.example.test/snapshots",
        **shift_env,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "prefix",
    [
        "",
        "http://bucket.s3.example.test/snapshots",
        "https:///snapshots",
        "https://user:secret@bucket.s3.example.test/snapshots",
        "https://bucket.s3.example.test/snapshots?",
        "https://bucket.s3.example.test/snapshots#",
        "https://bucket.s3.example.test:/snapshots",
        "https://bucket.s3.example.test:0/snapshots",
        "https://bucket.s3.example.test:65536/snapshots",
        "https://-bucket.s3.example.test/snapshots",
        "https://bucket.s3.example.test/snap\tshots",
        "https://bucket.s3.example.test/snap%zz",
        "https://bucket.s3.example.test/" + "s" * 501,
    ],
)
def test_api_startup_refuses_invalid_detection_media_prefix(prefix, monkeypatch):
    monkeypatch.setattr(settings, "DETECTION_MEDIA_BASE_URL", prefix)
    with pytest.raises(ValueError, match="DETECTION_MEDIA_BASE_URL") as exc, TestClient(app):
        pytest.fail("invalid detection media prefix allowed API startup")
    if prefix:
        assert prefix not in str(exc.value)


def test_runtime_engine_caps_driver_connect(tmp_path):
    result = _run_app_python(
        tmp_path,
        "-c",
        """
from unittest.mock import patch

from app.database import engine

with patch("psycopg.Connection.connect", side_effect=RuntimeError("synthetic driver")) as connect:
    try:
        engine.connect()
    except RuntimeError as exc:
        assert str(exc) == "synthetic driver"
    connect.assert_called_once()
    assert connect.call_args.kwargs["connect_timeout"] == 3
""",
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "override",
    [
        {"JWT_SECRET": ""},
        {"JWT_SECRET": "pendek"},
        {"JWT_ALGORITHM": "none"},
        {"ACCESS_TOKEN_EXPIRE_SECONDS": 0},
    ],
)
def test_invalid_auth_settings(override):
    with pytest.raises(ValueError):
        _settings(**override).validate_auth()


@pytest.mark.parametrize(
    ("start", "end", "invalid_field"),
    [
        ("19:00", "", "END"),
        ("", "07:00", "START"),
        ("7:00", "19:00", "START"),
        ("19:00:00", "07:00", "START"),
        ("19:00", "07:00+07:00", "END"),
        ("24:00", "07:00", "START"),
        ("19:00", "07:60", "END"),
        ("19:00", "19:00", "START"),
    ],
)
def test_api_import_rejects_invalid_night_shift(tmp_path, start, end, invalid_field):
    result = _run_app_python(
        tmp_path,
        "-c",
        "import app.config\nprint('shared settings loaded')\nimport app.main",
        VIOLATIONS_NIGHT_SHIFT_START=start,
        VIOLATIONS_NIGHT_SHIFT_END=end,
    )
    assert result.returncode != 0
    assert result.stdout == "shared settings loaded\n", result.stderr
    assert f"VIOLATIONS_NIGHT_SHIFT_{invalid_field}" in result.stderr


@pytest.fixture(params=[("invalid", "07:00"), ("19:00", "")], ids=["malformed", "partial"])
def invalid_night_shift_env(request):
    start, end = request.param
    return {
        "VIOLATIONS_NIGHT_SHIFT_START": start,
        "VIOLATIONS_NIGHT_SHIFT_END": end,
    }


def test_offline_alembic_ignores_invalid_night_shift(tmp_path, invalid_night_shift_env):
    # Use the real Alembic configuration without loading the checkout's .env.
    (tmp_path / "alembic").symlink_to(BACKEND_DIR / "alembic", target_is_directory=True)
    result = _run_app_python(
        tmp_path,
        "-m", "alembic", "-c", str(BACKEND_DIR / "alembic.ini"), "upgrade", "head", "--sql",
        **invalid_night_shift_env,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE alembic_version" in result.stdout
    assert result.stdout.startswith("BEGIN;")
    cutoff = result.stdout.index("LOCK TABLE users IN ACCESS EXCLUSIVE MODE")
    add_key = result.stdout.index("CREATE UNIQUE INDEX uq_users_username_ascii_key")
    drop_key = result.stdout.index("DROP INDEX uq_users_username_lower")
    advance = result.stdout.index("'authname0001' WHERE")
    assert cutoff < add_key < drop_key < advance < result.stdout.index("COMMIT;")
    assert result.stdout.rstrip().endswith("COMMIT;")


def test_seed_import_ignores_invalid_night_shift(tmp_path, invalid_night_shift_env):
    result = _run_app_python(tmp_path, "-c", "import app.seed", **invalid_night_shift_env)
    assert result.returncode == 0, result.stderr


def test_settings_loads_without_auth_secrets():
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        POSTGRES_DB="db",
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
        JWT_SECRET="",
        ADMIN_PASSWORD="",
        VIEWER_USERNAME="",
        VIEWER_PASSWORD="",
    )
    assert settings.database_url.database == "db"
    with pytest.raises(ValueError):
        settings.validate_auth()


def test_invalid_token_expiry_does_not_block_db_or_seed_settings():
    settings = _settings(
        ACCESS_TOKEN_EXPIRE_SECONDS="invalid-api-expiry",
        ADMIN_USERNAME="admin",
        ADMIN_PASSWORD="dummy-admin",
        VIEWER_USERNAME="viewer",
        VIEWER_PASSWORD="dummy-viewer",
    )
    assert settings.database_url.database == "db"
    settings.validate_seed()
    with pytest.raises(ValueError, match="ACCESS_TOKEN_EXPIRE_SECONDS") as exc:
        settings.validate_auth()
    assert "invalid-api-expiry" not in str(exc.value)


@pytest.mark.parametrize(
    ("configured", "expected"), [(None, 8), ("0", 0), ("12", 12), ("100", 100)]
)
def test_prediction_band_default_and_environment_override(monkeypatch, configured, expected):
    if configured is None:
        for name in os.environ.copy():
            if name.upper() == "PREDICTIONS_BAND_PCT":
                monkeypatch.delenv(name)
    else:
        monkeypatch.setenv("PREDICTIONS_BAND_PCT", configured)
    assert _settings().predictions_band_pct == expected


@pytest.mark.parametrize("configured", ["-1", "101"])
def test_prediction_band_rejects_values_outside_percentage_range(monkeypatch, configured):
    monkeypatch.setenv("PREDICTIONS_BAND_PCT", configured)
    with pytest.raises(ValueError, match="PREDICTIONS_BAND_PCT"):
        _ = _settings().predictions_band_pct


@pytest.fixture
def invalid_prediction_band_env():
    return {"PREDICTIONS_BAND_PCT": "private-invalid-prediction-band"}


def test_api_import_rejects_invalid_prediction_band(tmp_path, invalid_prediction_band_env):
    result = _run_app_python(
        tmp_path,
        "-c",
        "import app.config\nprint('shared settings loaded')\nimport app.main",
        **invalid_prediction_band_env,
    )
    assert result.returncode != 0
    assert result.stdout == "shared settings loaded\n", result.stderr
    assert "PREDICTIONS_BAND_PCT" in result.stderr
    assert invalid_prediction_band_env["PREDICTIONS_BAND_PCT"] not in result.stderr


def test_seed_import_ignores_invalid_prediction_band(tmp_path, invalid_prediction_band_env):
    result = _run_app_python(tmp_path, "-c", "import app.seed", **invalid_prediction_band_env)
    assert result.returncode == 0, result.stderr


def test_offline_alembic_ignores_invalid_prediction_band(tmp_path, invalid_prediction_band_env):
    (tmp_path / "alembic").symlink_to(BACKEND_DIR / "alembic", target_is_directory=True)
    result = _run_app_python(
        tmp_path,
        "-m", "alembic", "-c", str(BACKEND_DIR / "alembic.ini"), "upgrade", "head", "--sql",
        **invalid_prediction_band_env,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE alembic_version" in result.stdout
    assert result.stdout.rstrip().endswith("COMMIT;")
def test_bootstrap_username_pair_uses_only_ascii_case_equivalence():
    accounts = {"ADMIN_PASSWORD": "one", "VIEWER_PASSWORD": "two"}
    _settings(**accounts, ADMIN_USERNAME="\t ÉI ", VIEWER_USERNAME="éi").validate_seed()
    with pytest.raises(ValueError, match="ADMIN_USERNAME dan VIEWER_USERNAME"):
        _settings(**accounts, ADMIN_USERNAME="\t ÉI ", VIEWER_USERNAME="Éi").validate_seed()


def test_database_url_encodes_raw_credentials():
    from sqlalchemy.engine import make_url

    settings = _settings(POSTGRES_USER="user@site", POSTGRES_PASSWORD="p@ss:%/word")
    url = make_url(settings.database_url.render_as_string(hide_password=False))
    assert url.username == "user@site"
    assert url.password == "p@ss:%/word"
    assert url.database == "db"


def test_database_password_must_not_be_empty():
    with pytest.raises(ValueError):
        _settings(POSTGRES_PASSWORD="")


def test_settings_errors_do_not_render_input():
    with pytest.raises(ValueError) as exc:
        _settings(POSTGRES_PORT="private-invalid-value")
    assert "POSTGRES_PORT" in str(exc.value)
    assert "private-invalid-value" not in str(exc.value)


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({}, "TEST_DATABASE_DISPOSABLE"),
        (
            {"TEST_DATABASE_DISPOSABLE": "1", "TEST_POSTGRES_HOST": "192.0.2.1"},
            "TEST_POSTGRES_HOST must be 127.0.0.1",
        ),
        ({"TEST_DATABASE_DISPOSABLE": "1"}, "port does not match the container"),
    ],
)
def test_integration_requires_a_proven_disposable_target(tmp_path, override, error):
    docker = tmp_path / "docker"
    docker.write_text("#!/bin/sh\nprintf '%s\\n' \"$TEST_CONTAINER_INSPECT_JSON\"\n")
    docker.chmod(0o700)
    wrong_container = {
        "Id": "1234abcd",
        "State": {"Running": True},
        "Config": {
            "Image": "postgres:16-alpine",
            "Labels": {"ahm.disposable-test": "dummy-token"},
            "Env": [
                "POSTGRES_USER=test-user",
                "POSTGRES_PASSWORD=dummy",
                "POSTGRES_DB=isolated_test",
                "PGDATA=/var/lib/postgresql/data",
            ],
        },
        "HostConfig": {"Tmpfs": {"/var/lib/postgresql/data": ""}},
        "NetworkSettings": {
            "Ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "1"}]}
        },
    }
    env = {
        "PATH": str(tmp_path),
        "DOCKER_HOST": "unix:///unused/docker.sock",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(BACKEND_DIR),
        "TEST_POSTGRES_USER": "test-user",
        "TEST_POSTGRES_PASSWORD": "dummy",
        "TEST_POSTGRES_DB": "isolated_test",
        "TEST_POSTGRES_HOST": "127.0.0.1",
        "TEST_POSTGRES_PORT": "6543",
        "TEST_CONTAINER_ID": "1234",
        "TEST_CONTAINER_TOKEN": "dummy-token",
        "TEST_CONTAINER_INSPECT_JSON": json.dumps([wrong_container]),
        **override,
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys\n"
                "import pytest\n"
                "from unittest.mock import patch\n"
                "with patch('psycopg.connect', side_effect=AssertionError('Unverified DB connection')), "
                "patch('psycopg.Connection.connect', side_effect=AssertionError('Unverified DB connection')):\n"
                "    sys.exit(pytest.main(['-q', sys.argv[1]]))"
            ),
            f"{BACKEND_DIR / 'tests/test_seed.py'}::test_seed_first_run_creates_floor_zones_cameras",
        ],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "ERROR at setup" in result.stdout
    assert error in result.stdout
    assert "Unverified DB connection" not in result.stdout + result.stderr


def test_literal_password_from_environment_overrides_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PASSWORD='${EXPANDED}'\n")
    monkeypatch.setenv("EXPANDED", "wrong")
    monkeypatch.setenv("POSTGRES_PASSWORD", "${EXPANDED}@literal")
    values = {key: value for key, value in BASE.items() if key != "POSTGRES_PASSWORD"}
    settings = Settings(_env_file=env_file, **values)  # pyright: ignore[reportCallIssue]
    assert settings.database_url.password == "${EXPANDED}@literal"


def test_unix_socket_host_is_preserved_for_engine():
    from sqlalchemy import create_engine

    settings = _settings(POSTGRES_HOST="/var/run/postgresql")
    engine = create_engine(settings.database_url)
    assert engine.url.host == "/var/run/postgresql"


def test_pure_collection_ignores_dotenv_and_cannot_use_unverified_db(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_PORT=not-a-port\nJWT_SECRET=\n")
    script = """
import os
import sys

import psycopg
import pytest

def unexpected_connection(*args, **kwargs):
    pytest.fail("An unverified application engine reached psycopg")

psycopg.connect = unexpected_connection
psycopg.Connection.connect = unexpected_connection
assert pytest.main(["--collect-only", "-q", sys.argv[1]]) == 0

from app import database

assert os.environ["postgres_db"] == "other"
assert os.environ["PGHOSTADDR"] == "192.0.2.1"
assert os.environ["pgservice"] == "other"
with pytest.raises(RuntimeError, match="disposable"):
    database.engine.connect()
"""
    subprocess.run(
        [sys.executable, "-c", script, str(BACKEND_DIR / "tests/test_security.py")],
        cwd=tmp_path,
        env={
            "PYTHONPATH": str(BACKEND_DIR),
            "postgres_db": "other",
            "PGHOSTADDR": "192.0.2.1",
            "pgservice": "other",
        },
        check=True,
    )


def test_local_docker_socket_accepts_rootless_and_rejects_remote(monkeypatch):
    from conftest import _local_docker_host

    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "unix:///run/user/1000/docker.sock")
    assert _local_docker_host() == "unix:///run/user/1000/docker.sock"
    monkeypatch.setenv("DOCKER_HOST", "tcp://192.0.2.1:2375")
    with pytest.raises(RuntimeError, match="local Docker Unix socket"):
        _local_docker_host()


def test_docker_host_takes_precedence_over_context(monkeypatch):
    from conftest import _local_docker_host

    monkeypatch.setenv("DOCKER_CONTEXT", "different-context")
    monkeypatch.setenv("DOCKER_HOST", "unix:///run/user/1000/docker.sock")
    assert _local_docker_host() == "unix:///run/user/1000/docker.sock"
    monkeypatch.setenv("DOCKER_HOST", "tcp://192.0.2.1:2375")
    with pytest.raises(RuntimeError, match="local Docker Unix socket"):
        _local_docker_host()


def test_auth_environment_names_remain_case_insensitive(monkeypatch):
    for key in list(os.environ):
        if key.upper() == "JWT_SECRET":
            monkeypatch.delenv(key)
    monkeypatch.setenv("jwt_secret", "lowercase-secret")
    values = {key: value for key, value in BASE.items() if key != "JWT_SECRET"}
    assert Settings(_env_file=None, **values).JWT_SECRET == "lowercase-secret"  # pyright: ignore[reportCallIssue]


def test_fresh_test_database_does_not_touch_initial_database(engine):
    import uuid

    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    initial = create_engine(
        engine.url.set(database=os.environ["TEST_POSTGRES_DB"]), poolclass=NullPool
    )
    name = f"marker_{uuid.uuid4().hex}"
    schema_query = (
        "SELECT 'relation', n.nspname, c.relname, c.relkind::text "
        "FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' "
        "UNION ALL SELECT 'function', n.nspname, p.proname, p.oid::regprocedure::text "
        "FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' ORDER BY 1, 2, 3, 4"
    )
    try:
        with initial.begin() as connection:
            connection.exec_driver_sql(f'CREATE TABLE "{name}" (value integer)')
            connection.exec_driver_sql(f'INSERT INTO "{name}" VALUES (42)')
        with initial.connect() as connection:
            before = connection.exec_driver_sql(schema_query).all()
        env = os.environ.copy()
        env["TEST_ISOLATION_PROBE"] = name
        env.update(
            {
                "postgres_db": "other",
                "PGHOSTADDR": "invalid-address",
                "pgservice": "other",
            }
        )
        env.pop("TEST_ALEMBIC_CHECK", None)
        script = """
import sys
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

if exit_code := pytest.main(["-q", sys.argv[1]]):
    sys.exit(exit_code)

from app import database, main, seed

blocked = AssertionError("DB connection after fixture teardown")
with patch("psycopg.connect", side_effect=blocked), patch("psycopg.AsyncConnection.connect", side_effect=blocked):
    for engine in (database.engine, main.engine, seed.engine):
        with pytest.raises(RuntimeError, match="disposable"):
            engine.connect()
    with TestClient(main.app) as client, pytest.raises(RuntimeError, match="disposable"):
        client.get("/health")
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                f"{BACKEND_DIR / 'tests/test_config.py'}::test_isolation_probe",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        with initial.connect() as connection:
            assert connection.exec_driver_sql(schema_query).all() == before
            assert (
                connection.exec_driver_sql(f'SELECT value FROM "{name}"').scalar_one()
                == 42
            )
    finally:
        initial.dispose()


@pytest.mark.skipif(
    not os.environ.get("TEST_ISOLATION_PROBE"),
    reason="run only in the isolated fixture subprocess",
)
def test_isolation_probe(engine, session, monkeypatch):
    from fastapi.testclient import TestClient
    from psycopg import AsyncConnection
    from sqlalchemy import text

    from app import database, main, seed

    marker = os.environ["TEST_ISOLATION_PROBE"]
    name = engine.url.database
    assert name != os.environ["TEST_POSTGRES_DB"]
    assert name.startswith("run_") and name.endswith("_test")
    assert os.environ["POSTGRES_DB"] == name
    assert "postgres_db" not in os.environ
    assert not any(key.upper().startswith("PG") for key in os.environ)
    assert database.engine is engine
    assert main.engine is engine
    assert seed.engine is engine
    assert session.execute(text("SELECT current_database()")).scalar_one() == name
    with database.engine.connect() as connection:
        assert (
            connection.exec_driver_sql("SELECT current_database()").scalar_one() == name
        )
        assert (
            connection.exec_driver_sql("SELECT to_regclass(%s)", (marker,)).scalar_one()
            is None
        )
    with main.engine.connect() as connection:
        assert (
            connection.exec_driver_sql("SELECT current_database()").scalar_one() == name
        )

    connect = AsyncConnection.connect
    connected_databases = []

    async def checked_connect(*args, **kwargs):
        # Do not call the real driver if the probe picked anything but the verified target.
        verified = {
            "dbname": name,
            "host": engine.url.host,
            "port": engine.url.port,
            "user": engine.url.username,
            "password": engine.url.password,
        }
        if args or any(kwargs.get(key) != value for key, value in verified.items()):
            pytest.fail("Health probe did not use the verified engine URL", pytrace=False)
        assert kwargs["connect_timeout"] == 2
        connection = await connect(*args, **kwargs)
        connected_databases.append(connection.info.dbname)
        return connection

    monkeypatch.setattr(AsyncConnection, "connect", checked_connect)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
    assert connected_databases == [name]

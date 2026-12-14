import json
import logging
from pathlib import Path
from typing import cast
from uuid import UUID

import pytest
from alembic.config import CommandLine, Config
from fastapi import APIRouter
from fastapi.testclient import TestClient
from psycopg import AsyncConnection
from psycopg import OperationalError as DriverOperationalError
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import IntegrityError
from starlette.types import ExceptionHandler

from app.config import settings
from app.core.errors import integrity_handler
from app.database import engine as runtime_engine
from app.main import _App, app

LOG_NAME = "app.core.request_logging"


def request_log(caplog, response):
    records = [record for record in caplog.records if record.name == LOG_NAME]
    record, = records
    event = json.loads(record.getMessage())
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert UUID(hex=event["request_id"]).version == 4
    assert event["status"] == response.status_code
    assert event["duration_ms"] >= 0
    return event


def test_request_log_uses_full_template_and_server_generated_id(caplog):
    test_app = _App()
    router = APIRouter(prefix="/widgets")

    @router.post("/{widget_id}")
    def widget(widget_id: str):
        return {"widget_id": widget_id}

    test_app.include_router(router, prefix="/test")
    response = TestClient(test_app).post(
        "/test/widgets/path-marker?search=query-marker",
        headers={
            "X-Request-ID": "incoming-id-marker",
            "Authorization": "Bearer header-marker",
        },
        content="body-marker",
    )

    assert response.json() == {"widget_id": "path-marker"}
    event = request_log(caplog, response)
    assert event["method"] == "POST"
    assert event["route"] == "/test/widgets/{widget_id}"
    assert "-marker" not in caplog.text


@pytest.mark.parametrize("path", ["/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"])
def test_documentation_logs_the_registered_route(path, caplog):
    response = TestClient(app).get(f"{path}?search=query-marker")

    assert response.status_code == 200
    assert request_log(caplog, response)["route"] == path
    assert "query-marker" not in caplog.text


@pytest.mark.parametrize(
    ("method", "headers", "status", "code"),
    [
        ("POST", {"Authorization": "Bearer header-marker"}, 401, "UNAUTHORIZED"),
        ("POST", {"Content-Length": "65537"}, 413, "PAYLOAD_TOO_LARGE"),
        (
            "OPTIONS",
            {
                "Origin": "https://origin-marker.invalid",
                "Access-Control-Request-Method": "GET",
            },
            400,
            None,
        ),
    ],
)
def test_early_error_logs_without_raw_target_or_input(method, headers, status, code, caplog):
    response = TestClient(app).request(
        method,
        "/api/v1/path-marker?search=query-marker",
        headers=headers,
        content="body-marker",
    )

    assert response.status_code == status
    if code is not None:
        assert response.json()["error"]["code"] == code
    else:
        assert "access-control-allow-origin" not in response.headers
    assert request_log(caplog, response)["route"] == "<unrouted>"
    assert "-marker" not in caplog.text


def test_unmapped_integrity_error_logs_without_driver_diagnostics(caplog):
    test_app = _App()
    test_app.add_exception_handler(IntegrityError, cast(ExceptionHandler, integrity_handler))

    @test_app.get("/fail")
    def fail():
        raise IntegrityError(
            "sql-marker", {"value": "parameter-marker"}, ValueError("driver-marker"),
            hide_parameters=True,
        )

    response = TestClient(test_app).get("/fail")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert request_log(caplog, response)["error_type"] == "IntegrityError"
    assert "-marker" not in caplog.text


def test_health_db_failure_is_classified_without_driver_diagnostics(engine, caplog, monkeypatch):
    async def fail(*args, **kwargs):
        error = DriverOperationalError("sql-marker parameter-marker driver-marker credential-marker")
        logging.getLogger("psycopg").debug("connection failed: %s", str(error))
        logging.getLogger("psycopg").warning("error during rollback: %s", error)
        raise error

    caplog.set_level(logging.DEBUG, logger="psycopg")
    monkeypatch.setattr(AsyncConnection, "connect", fail)
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert request_log(caplog, response)["error_type"] == "OperationalError"
    record, = [record for record in caplog.records if record.name == "psycopg"]
    assert record.levelno == logging.WARNING
    assert "OperationalError" in record.getMessage()
    assert "-marker" not in caplog.text
    assert "-marker" not in response.text


def test_pool_cleanup_logs_error_type_without_driver_diagnostics(caplog):
    class BrokenDriverConnection:
        def close(self):
            raise DriverOperationalError("driver-marker")

    runtime_engine.pool._close_connection(cast(DBAPIConnection, BrokenDriverConnection()))

    assert runtime_engine.hide_parameters
    record, = [record for record in caplog.records if record.name == cast(logging.Logger, runtime_engine.pool.logger).name]
    assert record.levelno == logging.ERROR
    assert "OperationalError" in record.getMessage()
    assert record.exc_info is None
    assert "driver-marker" not in caplog.text


def test_alembic_connection_failure_reports_safe_nonzero_exit(monkeypatch, capsys, caplog):
    def fail_connect(*args, **kwargs):
        raise DriverOperationalError("driver-marker")

    monkeypatch.setattr("psycopg.connect", fail_connect)
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    cli = CommandLine()

    with pytest.raises(SystemExit) as caught:
        cli.run_cmd(config, cli.parser.parse_args(["upgrade", "head"]))

    assert caught.value.code != 0
    output = capsys.readouterr()
    assert "Database migration failed (OperationalError)" in output.out
    assert "driver-marker" not in output.out + output.err + caplog.text


def test_unhandled_db_cause_does_not_leak_when_uvicorn_logs_reraised_error(engine, caplog, monkeypatch):
    async def fail(*args, **kwargs):
        try:
            raise DriverOperationalError("sql-marker parameter-marker driver-marker credential-marker")
        except DriverOperationalError as exc:
            raise RuntimeError("wrapper-marker") from exc

    monkeypatch.setattr(AsyncConnection, "connect", fail)
    with TestClient(app) as client, pytest.raises(RuntimeError) as caught:
        client.get("/health")
    # Match the call made by Uvicorn when an ASGI callable raises.
    logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=caught.value)

    record, = [record for record in caplog.records if record.name == LOG_NAME]
    event = json.loads(record.getMessage())
    assert event["status"] == 500
    assert event["route"] == "/health"
    assert event["error_type"] == "RuntimeError"
    server_record, = [record for record in caplog.records if record.name == "uvicorn.error"]
    assert server_record.levelno == logging.ERROR
    assert "RuntimeError" in server_record.getMessage()
    assert server_record.exc_info is None
    assert "-marker" not in caplog.text

    caplog.clear()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/health", headers={"Origin": settings.FRONTEND_HOST})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert request_log(caplog, response)["error_type"] == "RuntimeError"
    assert "-marker" not in caplog.text
    assert "-marker" not in response.text

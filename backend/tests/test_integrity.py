import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import monotonic, sleep
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from c6_helpers import committed, committed_auth
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.pool import NullPool

from app.core.errors import integrity_handler
from app.database import get_session
from app.main import app
from app.models import Detection
from app.services import master


class _Orig(Exception):
    def __init__(self, sqlstate: str, constraint: str | None = None) -> None:
        self.sqlstate = sqlstate
        self.diag = SimpleNamespace(constraint_name=constraint)


def _exc(sqlstate: str, constraint: str | None = None) -> IntegrityError:
    return IntegrityError("stmt", {}, _Orig(sqlstate, constraint))


def _run(exc: IntegrityError):
    return asyncio.run(integrity_handler(Request({"type": "http"}), exc))


def _body(response) -> dict:
    return json.loads(bytes(response.body))


@pytest.mark.parametrize(
    ("sqlstate", "constraint", "status", "code", "message"),
    [
        ("23505", "uq_zones_name_lower", 409, "CONFLICT", "Nama zona sudah dipakai"),
        (
            "23505",
            "uq_cameras_name_lower",
            409,
            "CONFLICT",
            "Nama kamera sudah dipakai",
        ),
        ("23505", "uq_cameras_code_lower", 409, "CONFLICT", "Kode kamera sudah dipakai"),
        ("23505", None, 409, "CONFLICT", "Data sudah ada"),
        ("23503", None, 409, "CONFLICT", "Data terkait masih dipakai atau tidak ditemukan"),
        ("23514", None, 400, "VALIDATION_ERROR", "Input tidak valid"),
        ("99999", None, 500, "INTERNAL_ERROR", "Terjadi kesalahan server"),
    ],
)
def test_integrity_handler_mapping(sqlstate, constraint, status, code, message):
    response = _run(_exc(sqlstate, constraint))

    assert response.status_code == status
    assert _body(response)["error"] == {"code": code, "message": message}


def test_duplicate_race_returns_409(admin_client, session, floor, monkeypatch):
    def boom() -> None:
        raise _exc("23505", "uq_zones_name_lower")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Nama zona sudah dipakai"


def test_check_violation_returns_400(admin_client, session, floor, monkeypatch):
    def boom() -> None:
        raise _exc("23514")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_delete_race_returns_409(admin_client, session, zone_factory, monkeypatch):
    zone = zone_factory()

    def boom() -> None:
        raise _exc("23503")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.delete(f"/api/v1/zones/{zone.id}")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Data terkait masih dipakai atau tidak ditemukan"


def test_unknown_integrity_error_returns_500(
    admin_client, session, floor, monkeypatch
):
    def boom() -> None:
        raise _exc("99999")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.post(
        "/api/v1/zones", json={"name": "Race", "type": "parking", "capacity": 1}
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_real_unique_violation_returns_409(admin_client, session, zone_factory, monkeypatch):

    zone_factory(name="Real Race")
    monkeypatch.setattr(master, "name_taken", lambda *args, **kwargs: False)

    response = admin_client.post(
        "/api/v1/zones",
        json={"name": "Real Race", "type": "parking", "capacity": 1},
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Nama zona sudah dipakai"

    session.rollback()
    assert admin_client.get("/api/v1/zones").status_code == 200


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
def test_c_utf8_database_has_distinct_kelvin_lower(engine):
    ascii_name, kelvin_name = "Blok Utara", "BloK Utara"
    assert ascii_name.lower() == kelvin_name.lower()
    with engine.connect() as connection:
        observed = connection.exec_driver_sql(
            "SELECT current_setting('server_version_num')::int / 10000, "
            "pg_encoding_to_char(encoding), datlocprovider::text, datcollate, datctype, "
            "lower(%s), lower(%s) FROM pg_database WHERE datname = current_database()",
            (ascii_name, kelvin_name),
        ).one()
    assert observed == (16, "UTF8", "c", "C", "C", "blok utara", "bloK utara")
    print(f"PG major, encoding, provider, LC_COLLATE, LC_CTYPE, lower values: {tuple(observed)!r}")


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
def test_concurrent_zone_name_constraint_returns_409(engine, request: pytest.FixtureRequest):
    engine = create_engine(
        engine.url,
        poolclass=NullPool,
        connect_args={
            "connect_timeout": 2,
            "options": "-c statement_timeout=8000 -c idle_in_transaction_session_timeout=10000",
        },
    )
    request.addfinalizer(engine.dispose)
    suffix = uuid4().hex
    winner_name, loser_name = f"Race {suffix}", f"RACE {suffix}"
    with committed(engine) as setup:
        floor_id = setup.exec_driver_sql(
            "INSERT INTO floors (name) VALUES (%s) RETURNING id", (f"Floor {suffix}",)
        ).scalar_one()
        setup.commit()

    try:
        with (
            committed_auth(engine, role="admin") as auth,
            engine.connect().execution_options(isolation_level="AUTOCOMMIT") as observer,
            engine.connect() as request_connection,
            pytest.MonkeyPatch.context() as patch,
            TestClient(app) as client,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            observer.exec_driver_sql("SET statement_timeout = '1s'")
            request_pid = request_connection.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            request_connection.commit()

            def request_session():
                # Auth and the route still get separate sessions, on one owned backend.
                with Session(request_connection, expire_on_commit=False) as session:
                    yield session

            patch.setitem(app.dependency_overrides, get_session, request_session)
            future = None
            try:
                # Release the winner before aborting the request and joining its worker.
                with committed(engine) as winner:
                    winner_pid = winner.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
                    winner_id = winner.exec_driver_sql(
                        "INSERT INTO zones (floor_id, name, type, capacity) "
                        "VALUES (%s, %s, 'parking', 7) RETURNING id",
                        (floor_id, winner_name),
                    ).scalar_one()
                    future = pool.submit(
                        client.post,
                        "/api/v1/zones",
                        headers=auth.headers,
                        json={"name": loser_name, "type": "parking", "capacity": 1},
                    )
                    deadline = monotonic() + 5
                    while monotonic() < deadline and not future.done():
                        if observer.exec_driver_sql(
                            "SELECT EXISTS (SELECT FROM pg_stat_activity WHERE pid = %s "
                            "AND wait_event_type = 'Lock' AND wait_event = 'transactionid' "
                            "AND starts_with(query, 'INSERT INTO zones ') "
                            "AND %s = ANY(pg_blocking_pids(pid)))",
                            (request_pid, winner_pid),
                        ).scalar_one():
                            break
                        sleep(0.01)
                    else:
                        pytest.fail("API zone INSERT did not wait on the uncommitted winner")
                    winner.commit()
                response = future.result(timeout=5)
            finally:
                if future is not None and not future.done():
                    # The request cannot open another backend. Termination rolls back its
                    # transaction; statement_timeout is independent of the observer.
                    observer.exec_driver_sql("SELECT pg_terminate_backend(%s, 500)", (request_pid,))
            assert response.status_code == 409, response.json()
            assert response.json()["error"] == {"code": "CONFLICT", "message": "Nama zona sudah dipakai"}

        with committed(engine) as check:
            assert check.exec_driver_sql(
                "SELECT id, name, floor_id, capacity FROM zones WHERE lower(name) = lower(%s)",
                (winner_name,),
            ).all() == [(winner_id, winner_name, floor_id, 7)]
        print("API INSERT waited on the winner's transaction before commit; 409 CONFLICT; one unchanged winner.")
    finally:
        with committed(engine) as cleanup:
            cleanup.exec_driver_sql(
                "DELETE FROM zones WHERE name IN (%s, %s)", (winner_name, loser_name)
            )
            cleanup.exec_driver_sql("DELETE FROM floors WHERE id = %s", (floor_id,))
            cleanup.commit()


def test_stale_data_error_returns_404(admin_client, session, zone_factory, monkeypatch):
    zone = zone_factory()

    def boom() -> None:
        raise StaleDataError("UPDATE statement on table 'zones' expected to update 1 row(s); 0 were matched.")

    monkeypatch.setattr(session, "commit", boom)
    response = admin_client.put(
        f"/api/v1/zones/{zone.id}",
        json={"name": "Zona Baru", "type": "parking", "capacity": 2},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_people_flow_direction_null_rejected(session, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)
    session.add(
        Detection(
            kind="people_flow",
            detected_at=datetime(2026, 1, 1, tzinfo=UTC),
            zone_id=zone.id,
            camera_id=camera.id,
        )
    )

    with pytest.raises(IntegrityError) as exc_info:
        session.commit()
    orig = cast(_Orig, exc_info.value.orig)
    assert orig.diag.constraint_name == "ck_detections_kind_fields"
    session.rollback()




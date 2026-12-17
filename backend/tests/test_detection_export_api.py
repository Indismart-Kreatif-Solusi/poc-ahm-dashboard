"""CSV export over the real app, disposable PostgreSQL, and a loopback HTTP server."""

import asyncio
import csv
import io
import socket
import threading
import time
from codecs import BOM_UTF8
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from typing import cast
from urllib.parse import urlencode

import httpx
import pytest
import uvicorn
from anyio import to_thread
from c6_helpers import committed_auth, master_rows
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import OperationalError, ServerCursor
from psycopg.errors import ConnectionTimeout
from sqlalchemy import event, text
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.types import ExceptionHandler

from app.config import settings
from app.core.errors import AppError, app_error_handler
from app.database import create_database_engine
from app.main import app
from app.routes.detections import router as detections_router

_PATH = "/api/v1/detections/export"
_LIST = "/api/v1/detections"
_NOW = datetime.fromisoformat("2026-11-16T16:35:02+07:00")
_HEADER = ["Waktu", "ID event", "Jenis", "Zona", "Kamera", "Arah", "Snapshot URL"]


@pytest.fixture(autouse=True)
def _freeze_d3_clock(monkeypatch):
    monkeypatch.setattr("app.core.time.now_utc", lambda: _NOW)


@pytest.fixture
def pooled_engine(engine, monkeypatch):
    pooled = create_database_engine(engine.url, pool_size=1, max_overflow=0, pool_timeout=3, pool_pre_ping=True)
    try:
        monkeypatch.setattr("app.database.engine", pooled)
        monkeypatch.setattr("app.main.engine", pooled)
        yield pooled
    finally:
        pooled.dispose()


def _rows(response):
    assert response.status_code == 200, response.text
    assert response.content.startswith(BOM_UTF8)
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))


def test_export_csv_attachment(viewer_client, admin_client, zone_factory, camera_factory, detection_factory):
    zone = zone_factory(name="Zona Éksit")
    camera = camera_factory(zone, name='Kamera "Utara", 1')
    detection = detection_factory(
        zone, camera, detected_at=datetime.fromisoformat("2026-11-16T00:00:00+07:00"),
        kind="safe_zone_violation", direction=None, violation_type="restricted_zone",
        snapshot_key="snapshot.jpg", thumbnail_key="not-in-csv.jpg",
    )
    reply = viewer_client.get(_PATH, headers={"Origin": settings.FRONTEND_HOST})
    assert _rows(reply) == [_HEADER, [
        "2026-11-16T00:00:00+07:00", f"SZ-{detection.id}", "Pelanggaran safe zone",
        "Zona Éksit", 'Kamera "Utara", 1', "", "https://media.example.test/snapshots/snapshot.jpg",
    ]]
    assert reply.headers["content-type"] == "text/csv; charset=utf-8"
    assert reply.headers["cache-control"] == "no-store"
    assert "content-length" not in reply.headers
    assert reply.headers["content-disposition"] == (
        'attachment; filename="history-deteksi_2026-11-16_2026-11-16.csv"'
    )
    assert reply.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
    assert "content-disposition" in reply.headers["access-control-expose-headers"].lower().split(", ")

    empty = admin_client.get(
        _PATH, params={"start_date": "2026-11-14", "end_date": "2026-11-15"},
        headers={"Origin": "https://other.example.test"},
    )
    assert _rows(empty) == [_HEADER]
    assert empty.headers["content-disposition"] == (
        'attachment; filename="history-deteksi_2026-11-14_2026-11-15.csv"'
    )
    assert "access-control-allow-origin" not in empty.headers


@pytest.mark.parametrize("key", ["page", "per_page"])
def test_export_rejects_pagination(viewer_client, key):
    reply = viewer_client.get(_PATH, params={key: 1})
    assert reply.status_code == 400
    assert reply.json()["error"]["code"] == "VALIDATION_ERROR"
    assert [x["field"] for x in reply.json()["error"]["details"]] == [key]
    assert "content-disposition" not in reply.headers
    assert _rows(viewer_client.get(_PATH)) == [_HEADER]


def test_export_auth_and_filter_errors_are_json(client, viewer_client):
    missing = client.get(_PATH)
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer"
    for params, status, code in (
        ({"camera_id": 2_147_483_647}, 404, "NOT_FOUND"),
        ({"start_date": "2026-11-16"}, 400, "VALIDATION_ERROR"),
    ):
        reply = viewer_client.get(_PATH, params=params)
        assert reply.status_code == status
        assert reply.json()["error"]["code"] == code
        assert "content-disposition" not in reply.headers


def test_export_requires_verified_claims_even_with_a_bearer(engine):
    without_auth_middleware = FastAPI()
    without_auth_middleware.add_exception_handler(AppError, cast(ExceptionHandler, app_error_handler))
    without_auth_middleware.include_router(detections_router, prefix="/api/v1")
    with committed_auth(engine) as auth, TestClient(without_auth_middleware) as client:
        reply = client.get(_PATH, headers=auth.headers)
    assert reply.status_code == 401
    assert reply.headers["www-authenticate"] == "Bearer"
    assert "content-disposition" not in reply.headers


def test_export_does_not_truncate_after_5000(viewer_client, session, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)
    event_ids = session.execute(text("""
        INSERT INTO detections (camera_id, zone_id, kind, direction, detected_at)
        SELECT :camera, :zone, 'people_flow', 'IN',
               TIMESTAMPTZ '2026-11-16 00:00:00+07' + n * INTERVAL '1 second'
        FROM generate_series(1, 5001) AS n
        RETURNING id
        """), {"camera": camera.id, "zone": zone.id}).scalars().all()
    session.commit()
    rows = _rows(viewer_client.get(_PATH, params={
        "sort": "-detected_at", "zone_id": zone.id, "camera_id": camera.id,
        "q": "Kamera", "direction": "IN", "type": "people_flow", "has_snapshot": "false",
    }))
    assert rows[0] == _HEADER
    assert [row[1] for row in rows[1:]] == [f"CE-{id_}" for id_ in reversed(event_ids)]
    assert rows[1][-2:] == ["IN", ""]


def test_export_database_deadline_before_headers_releases_slot(engine, monkeypatch):
    locked = threading.Event()
    release = threading.Event()

    def hold_lock():
        with engine.begin() as blocker:
            blocker.exec_driver_sql("LOCK TABLE detections IN ACCESS EXCLUSIVE MODE")
            locked.set()
            return release.wait(2)

    monkeypatch.setattr("app.adapters.detection_export._STATEMENT_TIMEOUT_MS", 50)
    with committed_auth(engine) as auth, TestClient(app) as client, ThreadPoolExecutor(1) as worker:
        blocker = worker.submit(hold_lock)
        try:
            assert locked.wait(2), "lock was not acquired"
            reply = client.get(_PATH, headers=auth.headers)
        finally:
            release.set()
        assert blocker.result(timeout=3), "fallback released the lock before the export timed out"
        assert reply.status_code == 503
        assert reply.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "content-disposition" not in reply.headers
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]


def test_export_auth_recheck_is_bounded_by_statement_timeout(engine, monkeypatch):
    queries = 0

    def pause_recheck(conn, _cursor, statement, *_args):
        nonlocal queries
        if "FROM auth_sessions LEFT OUTER JOIN users" in statement:
            queries += 1
            if queries == 2:
                conn.exec_driver_sql("SELECT pg_sleep(0.5)").close()

    monkeypatch.setattr("app.adapters.detection_export._STATEMENT_TIMEOUT_MS", 50)
    with committed_auth(engine) as auth, TestClient(app) as client:
        event.listen(engine, "before_cursor_execute", pause_recheck)
        try:
            reply = client.get(_PATH, headers=auth.headers)
        finally:
            event.remove(engine, "before_cursor_execute", pause_recheck)
        assert queries == 2
        assert reply.status_code == 503
        assert reply.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "content-disposition" not in reply.headers
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]


def test_export_rechecks_revocation_after_configuring_timeout(engine):
    def revoke_after_setting_timeout(_conn, _cursor, statement, *_args):
        if "statement_timeout" in statement:
            auth.revoke()

    with committed_auth(engine) as auth, TestClient(app) as client:
        event.listen(engine, "after_cursor_execute", revoke_after_setting_timeout)
        try:
            reply = client.get(_PATH, headers=auth.headers)
        finally:
            event.remove(engine, "after_cursor_execute", revoke_after_setting_timeout)
        assert reply.status_code == 401
        assert reply.headers["www-authenticate"] == "Bearer"
        assert reply.json()["error"]["code"] == "UNAUTHORIZED"
        assert "content-disposition" not in reply.headers


@pytest.mark.parametrize(
    ("error", "status"), [(PoolTimeoutError, 503), (ConnectionTimeout, 503), (OperationalError, 500)]
)
def test_export_handles_only_timeout_errors_at_connect(engine, error, status):
    connects = 0

    def interrupt_export_connect(*_args):
        nonlocal connects
        connects += 1
        if connects == 2:
            raise error("synthetic driver connect failure")

    with committed_auth(engine) as auth, TestClient(app, raise_server_exceptions=False) as client:
        event.listen(engine, "do_connect", interrupt_export_connect)
        try:
            reply = client.get(_PATH, headers=auth.headers)
        finally:
            event.remove(engine, "do_connect", interrupt_export_connect)
        assert "content-disposition" not in reply.headers
        assert reply.status_code == status
        if status == 503:
            assert reply.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]


@pytest.mark.parametrize("limit", ["_IO_TIMEOUT_SECONDS", "_TOTAL_TIMEOUT_SECONDS"], ids=["per-wait", "total"])
def test_export_client_deadline_discards_stalled_reused_preping(pooled_engine, monkeypatch, limit):
    dialect = pooled_engine.dialect
    ping = dialect.do_ping
    pinged = []

    def stall_export_ping(connection):
        pinged.append(connection)
        if len(pinged) == 2:  # After the request's middleware auth checkout.
            with monkeypatch.context() as patch:
                patch.setattr(dialect, "_dialect_specific_select_one", "SELECT pg_sleep(1.25)")
                return ping(connection)
        return ping(connection)

    monkeypatch.setattr(f"app.adapters.detection_export.{limit}", 0.25)
    with committed_auth(pooled_engine) as auth, TestClient(app) as client:
        monkeypatch.setattr(dialect, "do_ping", stall_export_ping)
        reply = client.get(_PATH, headers=auth.headers)
        assert reply.status_code == 503
        assert reply.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "content-disposition" not in reply.headers
        assert len(pinged) == 2 and pinged[0] is pinged[1] and pinged[1].closed
        assert pooled_engine.pool.checkedout() == 0
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]
        assert pinged[2] is not pinged[1]


def test_export_returns_pool_record_when_cleanup_budget_expires_at_isolation_reset(
    engine, pooled_engine, monkeypatch,
):
    dialect = pooled_engine.dialect
    reset = dialect.reset_isolation_level
    resetting = False
    connections = []

    def reset_after_deadline(connection):
        nonlocal resetting
        connections.append(connection)
        resetting = True
        try:
            reset(connection)
        finally:
            resetting = False

    with committed_auth(engine) as auth, TestClient(app) as client:
        monkeypatch.setattr(dialect, "reset_isolation_level", reset_after_deadline)
        monkeypatch.setattr("app.database.monotonic", lambda: float("inf") if resetting else time.monotonic())
        reply = client.get(_PATH, headers=auth.headers)
        assert pooled_engine.pool.checkedin() == 1
        assert _rows(reply) == [_HEADER]
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]
        assert len(connections) == 2 and connections[0] is connections[1] and not connections[0].closed


def _insert_event(connection, master):
    return connection.execute(text("""
        INSERT INTO detections (camera_id, zone_id, kind, direction, detected_at)
        VALUES (:camera_id, :zone_id, 'people_flow', 'IN', TIMESTAMPTZ '2026-11-16 08:00:00+07')
        RETURNING id
    """), master.params).scalar_one()


def test_export_search_keeps_snapshot_across_concurrent_camera_rename(engine):
    renamed = False

    def rename_after_master_validation(_conn, _cursor, statement, *_args):
        nonlocal renamed
        if not renamed and "SELECT cameras.id" in statement:
            renamed = True
            with engine.begin() as writer:
                writer.execute(
                    text("UPDATE cameras SET name = 'Different Name' WHERE id = :camera_id"),
                    {"camera_id": master.camera_id},
                )

    with master_rows(engine) as master, committed_auth(engine) as auth, TestClient(app) as client:
        with engine.begin() as connection:
            event_id = _insert_event(connection, master)
            connection.execute(
                text("UPDATE cameras SET name = 'Original Name' WHERE id = :camera_id"),
                {"camera_id": master.camera_id},
            )
        filters = {"camera_id": master.camera_id, "q": "Original Name"}
        event.listen(engine, "after_cursor_execute", rename_after_master_validation)
        try:
            rows = _rows(client.get(_PATH, params=filters, headers=auth.headers))
        finally:
            event.remove(engine, "after_cursor_execute", rename_after_master_validation)
        assert renamed
        assert [(row[1], row[4]) for row in rows[1:]] == [(f"CE-{event_id}", "Original Name")]
        assert _rows(client.get(_PATH, params=filters, headers=auth.headers)) == [_HEADER]


async def _request(state, headers, *, path=_PATH, params=(), receive=None, send=None):
    messages: list[dict] = []
    disconnected = asyncio.Event()

    async def idle():
        await disconnected.wait()
        return {"type": "http.disconnect"}

    async def capture(message):
        messages.append(message)

    async def receive_request():
        nonlocal receive_body
        if receive_body:
            receive_body = False
            return {"type": "http.request", "body": b"", "more_body": False}
        return await (receive or idle)()

    receive_body = True
    await app({
        "type": "http", "http_version": "1.1", "asgi": {"spec_version": "2.4"},
        "scheme": "http", "method": "GET", "path": path, "query_string": urlencode(params).encode(), "root_path": "",
        "headers": [(name.lower().encode(), value.encode()) for name, value in headers.items()],
        "client": ("127.0.0.1", 1234), "server": ("127.0.0.1", 8000), "state": state,
    }, receive_request, send or capture)
    return messages


@pytest.mark.parametrize("during", ["fetch", "send", "timeout", "total", "cancel"])
def test_export_interruption_keeps_slot_until_cleanup(engine, monkeypatch, during):
    from app.adapters import detection_export

    fetching = threading.Event()
    release_fetch = threading.Event()
    cursor_closed = threading.Event()
    source = detection_export.open_export_rows

    @contextmanager
    def blocking_rows(*args, **kwargs):
        with source(*args, **kwargs) as (first, last, rows):
            def wrapped():
                if during in ("fetch", "cancel") and not fetching.is_set():
                    fetching.set()
                    assert release_fetch.wait(4), "fetch was not released by the test"
                yield from rows

            yield first, last, wrapped()
        cursor_closed.set()

    monkeypatch.setattr(detection_export, "open_export_rows", blocking_rows)
    if during == "timeout":
        monkeypatch.setattr(detection_export, "_SEND_TIMEOUT_SECONDS", 0.5)
    if during == "total":
        monkeypatch.setattr(detection_export, "_TOTAL_TIMEOUT_SECONDS", 0.5)

    async def exercise(headers):
        async with app.router.lifespan_context(app) as state:
            blocked_send = asyncio.Event()
            disconnect = asyncio.Event()
            received_disconnect = asyncio.Event()
            sent = []

            async def receive():
                await disconnect.wait()
                received_disconnect.set()
                return {"type": "http.disconnect"}

            async def send(message):
                sent.append(message)
                if message["type"] == "http.response.body" and message.get("more_body"):
                    blocked_send.set()
                    await asyncio.Event().wait()

            active = asyncio.create_task(_request(state, headers, receive=receive, send=send))
            try:
                if during in ("fetch", "cancel"):
                    assert await asyncio.to_thread(fetching.wait, 4)
                    if during == "cancel":
                        active.cancel()
                        await asyncio.sleep(0)
                    else:
                        disconnect.set()
                        await asyncio.wait_for(received_disconnect.wait(), 4)
                else:
                    await asyncio.wait_for(blocked_send.wait(), 4)
                if during not in ("timeout", "total"):
                    busy = await _request(state, headers)
                    assert busy[0]["status"] == 503
                    assert b"SERVICE_UNAVAILABLE" in busy[-1]["body"]
                    if during == "send":
                        for params, field in (
                            ({"page": 1}, "page"),
                            ({"per_page": 1}, "per_page"),
                            ({"start_date": "2026-11-16"}, "end_date"),
                            ({"start_date": "2026-08-19", "end_date": "2026-11-17"}, "end_date"),
                        ):
                            invalid = await _request(state, headers, params=params)
                            assert invalid[0]["status"] == 400, params
                            assert b"VALIDATION_ERROR" in invalid[-1]["body"]
                            assert f'"field":"{field}"'.encode() in invalid[-1]["body"]
                    assert (await _request(state, headers, path=_LIST))[0]["status"] == 200
                if during in ("fetch", "cancel"):
                    assert not cursor_closed.is_set()
                    assert not active.done()
            finally:
                if during == "send":
                    disconnect.set()
                release_fetch.set()
                if during == "cancel":
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(active, 5)
                elif during in ("timeout", "total"):
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(active, 5)
                else:
                    await asyncio.wait_for(active, 5)
            assert cursor_closed.is_set()
            assert not any(m["type"] == "http.response.body" and not m.get("more_body") for m in sent)
            assert (await _request(state, headers))[0]["status"] == 200

    with committed_auth(engine) as auth:
        asyncio.run(exercise(auth.headers))


def test_export_native_cancel_joins_inflight_checkout_before_checkin(engine):
    checking_out = threading.Event()
    release = threading.Event()
    checking_in = threading.Event()
    release_checkin = threading.Event()
    returned = threading.Event()
    checkouts = 0
    export_connection = None
    export_sql = []

    def checkout(connection, *_args):
        nonlocal checkouts, export_connection
        checkouts += 1
        if checkouts == 2:
            export_connection = connection
            checking_out.set()
            assert release.wait(4)

    def checkin(connection, _record):
        if connection is export_connection:
            checking_in.set()
            assert release_checkin.wait(4)
            returned.set()

    def executed(connection, _cursor, statement, *_args):
        if connection.connection.dbapi_connection is export_connection:
            export_sql.append(statement)

    async def exercise(headers):
        async with app.router.lifespan_context(app) as state:
            request = asyncio.create_task(_request(state, headers))
            try:
                assert await asyncio.to_thread(checking_out.wait, 4)
                request.cancel()
                await asyncio.sleep(0)
                assert (await _request(state, headers))[0]["status"] == 503
                assert not request.done()
                assert not returned.is_set()
                release.set()
                assert await asyncio.to_thread(checking_in.wait, 4)
                request.cancel()
                await asyncio.sleep(0)
                assert (await _request(state, headers))[0]["status"] == 503
                assert not request.done()
                assert not returned.is_set()
            finally:
                release.set()
                release_checkin.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(request, 5)
            assert returned.is_set()
            assert not export_sql
            assert (await _request(state, headers))[0]["status"] == 200

    with committed_auth(engine) as auth:
        event.listen(engine, "checkout", checkout)
        event.listen(engine, "checkin", checkin)
        event.listen(engine, "before_cursor_execute", executed)
        try:
            asyncio.run(exercise(auth.headers))
        finally:
            event.remove(engine, "before_cursor_execute", executed)
            event.remove(engine, "checkin", checkin)
            event.remove(engine, "checkout", checkout)


@pytest.mark.parametrize("interrupt", ["native", "disconnect"])
def test_export_interruption_does_not_start_queued_chunk(engine, monkeypatch, interrupt):
    from app.adapters import detection_export

    encode = detection_export.iter_csv_chunks
    source = detection_export.open_export_rows
    next_chunk = threading.Event()
    cursor_open = threading.Event()
    connection_returned = threading.Event()
    export_connection = None

    @contextmanager
    def observe_rows(session, *args, **kwargs):
        nonlocal export_connection
        with source(session, *args, **kwargs) as result:
            export_connection = session.connection().connection.dbapi_connection
            cursor_open.set()
            yield result

    def checkin(connection, _record):
        if connection is export_connection:
            connection_returned.set()

    def observe_chunks(rows, *, chunk_bytes):
        stream = encode(rows, chunk_bytes=chunk_bytes)
        yield next(stream)
        next_chunk.set()
        yield from stream

    monkeypatch.setattr(detection_export, "iter_csv_chunks", observe_chunks)
    monkeypatch.setattr(detection_export, "open_export_rows", observe_rows)
    monkeypatch.setattr(detection_export, "_CHUNK_BYTES", 32)
    monkeypatch.setattr(detection_export, "_BATCH_ROWS", 1)

    async def exercise(headers):
        async with app.router.lifespan_context(app) as state:
            limiter = to_thread.current_default_thread_limiter()
            limiter.total_tokens = 1
            held = asyncio.Event()
            disconnect = asyncio.Event()
            observed_disconnect = asyncio.Event()
            borrower = object()

            async def send(message):
                if message["type"] == "http.response.body" and message.get("more_body") and not held.is_set():
                    limiter.acquire_on_behalf_of_nowait(borrower)
                    held.set()

            async def receive():
                await disconnect.wait()
                observed_disconnect.set()
                return {"type": "http.disconnect"}

            request = asyncio.create_task(_request(state, headers, receive=receive, send=send))
            try:
                async with asyncio.timeout(4):
                    await held.wait()
                    while not limiter.statistics().tasks_waiting:
                        await asyncio.sleep(0)
                    assert cursor_open.is_set() and not connection_returned.is_set()
                if interrupt == "native":
                    request.cancel()
                else:
                    disconnect.set()
                    await asyncio.wait_for(observed_disconnect.wait(), 4)
                # Shield the assertion's timer from the request's joined cleanup.
                if interrupt == "native":
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(asyncio.shield(request), 1)
                else:
                    await asyncio.wait_for(asyncio.shield(request), 1)
                assert connection_returned.is_set()
                assert state is not None
                assert state["detection_export_slot"].value == 1
            finally:
                if held.is_set():
                    limiter.release_on_behalf_of(borrower)
                if interrupt == "native":
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(request, 5)
                else:
                    disconnect.set()
                    await asyncio.wait_for(request, 5)
            assert not next_chunk.is_set()
            assert (await _request(state, headers))[0]["status"] == 200

    with master_rows(engine) as master, committed_auth(engine) as auth:
        with engine.begin() as connection:
            for _ in range(3):
                _insert_event(connection, master)
        event.listen(engine, "checkin", checkin)
        try:
            asyncio.run(exercise(auth.headers))
        finally:
            event.remove(engine, "checkin", checkin)


@pytest.mark.parametrize("block_phase", ["declare", "fetch"])
def test_export_native_cancel_does_not_begin_another_fetch(engine, monkeypatch, block_phase):
    execute = ServerCursor.execute
    fetchmany = ServerCursor.fetchmany
    blocked = threading.Event()
    release = threading.Event()
    fetches = []

    def hold_declare(cursor, *args, **kwargs):
        result = execute(cursor, *args, **kwargs)
        if block_phase == "declare" and not blocked.is_set():
            blocked.set()
            assert release.wait(4)
        return result

    def hold_first_fetch(cursor, size=0):
        fetches.append(size)
        if block_phase == "fetch" and not blocked.is_set():
            blocked.set()
            assert release.wait(4)
        return fetchmany(cursor, size)

    monkeypatch.setattr(ServerCursor, "execute", hold_declare)
    monkeypatch.setattr(ServerCursor, "fetchmany", hold_first_fetch)
    monkeypatch.setattr("app.adapters.detection_export._BATCH_ROWS", 1)

    async def exercise(headers):
        async with app.router.lifespan_context(app) as state:
            request = asyncio.create_task(_request(state, headers))
            try:
                assert await asyncio.to_thread(blocked.wait, 4)
                request.cancel()
                await asyncio.sleep(0)
            finally:
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(request, 5)
            assert len(fetches) == (0 if block_phase == "declare" else 1)
            assert (await _request(state, headers))[0]["status"] == 200

    with master_rows(engine) as master, committed_auth(engine) as auth:
        with engine.begin() as connection:
            for _ in range(3):
                _insert_event(connection, master)
        asyncio.run(exercise(auth.headers))


@contextmanager
def _loopback_server():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(app, log_config=None, access_log=False, lifespan="on", ws="none")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=4, trust_env=False) as client:
                deadline = time.monotonic() + 4
                while not server.started:
                    assert thread.is_alive() and time.monotonic() < deadline
                    time.sleep(0.01)
                yield client
        finally:
            server.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


def test_export_loopback_client_observes_late_failure(engine, monkeypatch):
    from app.adapters import detection_export

    release = threading.Event()
    encode = detection_export.iter_csv_chunks

    def break_once(rows, *, chunk_bytes):
        should_fail = not release.is_set()
        stream = encode(rows, chunk_bytes=chunk_bytes)
        yield next(stream)
        if should_fail:
            assert release.wait(4)
            raise RuntimeError("synthetic late serialization failure")
        yield from stream

    monkeypatch.setattr(detection_export, "iter_csv_chunks", break_once)
    with committed_auth(engine) as auth, _loopback_server() as client:
        with client.stream("GET", _PATH, headers=auth.headers) as response:
            body = response.iter_raw()
            try:
                assert response.status_code == 200
                assert next(body).startswith(BOM_UTF8)
            finally:
                release.set()
            # The already-started HTTP body must be incomplete, not a successful short CSV.
            with pytest.raises(httpx.RemoteProtocolError):
                for _ in body:
                    pass
        assert client.get(_LIST, headers=auth.headers).status_code == 200
        assert _rows(client.get(_PATH, headers=auth.headers)) == [_HEADER]


def test_export_aborts_when_sql_times_out_after_the_first_chunk(engine, monkeypatch):
    from app.adapters import detection_export

    source = detection_export.open_export_rows
    allow_fetch = threading.Event()
    failed = threading.Event()

    @contextmanager
    def stall_once(session, *args, **kwargs):
        with source(session, *args, **kwargs) as (first, last, rows):
            def wrapped():
                yield next(rows)
                if not failed.is_set():
                    assert allow_fetch.wait(4)
                    failed.set()
                    session.execute(text("SELECT pg_sleep(2)")).close()
                yield from rows

            yield first, last, wrapped()

    monkeypatch.setattr(detection_export, "_CHUNK_BYTES", 96)
    monkeypatch.setattr(detection_export, "_STATEMENT_TIMEOUT_MS", 250)
    monkeypatch.setattr(detection_export, "open_export_rows", stall_once)
    with master_rows(engine) as master, committed_auth(engine) as auth, _loopback_server() as client:
        with engine.begin() as connection:
            _insert_event(connection, master)
        with client.stream("GET", _PATH, headers=auth.headers) as response:
            body = response.iter_raw()
            try:
                assert response.status_code == 200
                assert next(body).startswith(BOM_UTF8)
            finally:
                allow_fetch.set()
            with pytest.raises(httpx.RemoteProtocolError):
                for _ in body:
                    pass
        assert failed.is_set()
        assert len(_rows(client.get(_PATH, headers=auth.headers))) == 2


def test_export_client_deadline_aborts_late_fetch_and_replaces_connection(pooled_engine, monkeypatch):
    from app.adapters import detection_export

    stalled = []
    discarded = []

    def delay_second_row(_conn, cursor, statement, parameters, *_args):
        if isinstance(cursor, ServerCursor) and not stalled:
            stalled.append(cursor.connection)
            # With one row per FETCH, the server only evaluates the delay on the second FETCH.
            statement = (
                "SELECT exported.*, pg_sleep(CASE WHEN row_number() OVER () = 2 THEN 1.25 ELSE 0 END) "
                f"FROM ({statement}) AS exported"
            )
        return statement, parameters

    def invalidate(connection, _record, _error):
        discarded.append(connection)

    monkeypatch.setattr(detection_export, "_CHUNK_BYTES", 32)
    monkeypatch.setattr(detection_export, "_BATCH_ROWS", 1)
    monkeypatch.setattr(detection_export, "_IO_TIMEOUT_SECONDS", 0.25)
    with master_rows(pooled_engine) as master, committed_auth(pooled_engine) as auth, _loopback_server() as client:
        with pooled_engine.begin() as connection:
            for _ in range(3):
                _insert_event(connection, master)
        event.listen(pooled_engine, "before_cursor_execute", delay_second_row, retval=True)
        event.listen(pooled_engine, "invalidate", invalidate)
        try:
            with client.stream("GET", _PATH, headers=auth.headers) as response:
                body = response.iter_raw()
                assert response.status_code == 200
                assert next(body).startswith(BOM_UTF8)
                with pytest.raises(httpx.RemoteProtocolError):
                    for _ in body:
                        pass
            assert stalled[0].closed and discarded == stalled
            assert pooled_engine.pool.checkedout() == 0
            assert len(_rows(client.get(_PATH, headers=auth.headers))) == 4
        finally:
            event.remove(pooled_engine, "invalidate", invalidate)
            event.remove(pooled_engine, "before_cursor_execute", delay_second_row)


def test_export_disconnect_bounds_cursor_cleanup(pooled_engine, monkeypatch):
    close = ServerCursor.close
    stalled = []
    discarded = []

    def stall_close(cursor):
        if not stalled and not cursor.closed:
            stalled.append(cursor.connection)
            cursor.connection.execute("SELECT pg_sleep(1.25)").close()
        return close(cursor)

    def invalidate(connection, _record, _error):
        discarded.append(connection)

    async def exercise(headers):
        async with app.router.lifespan_context(app) as state:
            disconnect = asyncio.Event()
            sent = []

            async def receive():
                await disconnect.wait()
                return {"type": "http.disconnect"}

            async def send(message):
                sent.append(message)
                if message["type"] == "http.response.body":
                    disconnect.set()
                    await asyncio.Event().wait()

            async with asyncio.timeout(4):
                await _request(state, headers, receive=receive, send=send)
            assert sent[0]["status"] == 200
            assert not any(m["type"] == "http.response.body" and not m.get("more_body") for m in sent)
            assert stalled[0].closed and discarded == stalled
            assert pooled_engine.pool.checkedout() == 0
            assert (await _request(state, headers))[0]["status"] == 200

    monkeypatch.setattr(ServerCursor, "close", stall_close)
    monkeypatch.setattr("app.adapters.detection_export._CHUNK_BYTES", 32)
    monkeypatch.setattr("app.adapters.detection_export._BATCH_ROWS", 1)
    monkeypatch.setattr("app.adapters.detection_export._CLEANUP_TIMEOUT_SECONDS", 0.25)
    with master_rows(pooled_engine) as master, committed_auth(pooled_engine) as auth:
        with pooled_engine.begin() as connection:
            for _ in range(3):
                _insert_event(connection, master)
        event.listen(pooled_engine, "invalidate", invalidate)
        try:
            asyncio.run(exercise(auth.headers))
        finally:
            event.remove(pooled_engine, "invalidate", invalidate)

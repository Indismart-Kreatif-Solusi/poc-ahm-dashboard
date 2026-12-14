import asyncio
from contextlib import AsyncExitStack
from time import perf_counter

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import _HEALTH_DEADLINE_S, app
from app.services.camera_event_stream import CameraEventStream


def test_health_uses_disposable_database_when_request_pool_is_unavailable(client, engine, monkeypatch):
    def unavailable():
        raise OperationalError("SELECT 1", {}, Exception("request pool unavailable"))

    monkeypatch.setattr(engine, "connect", unavailable)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_503_when_database_is_down(engine, monkeypatch):
    async def fail_connect(*args, **kwargs):
        raise psycopg.OperationalError("synthetic connection failure")

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail_connect)

    with TestClient(app) as client:
        response = client.get("/health")

    _assert_unavailable(response)


def _assert_unavailable(response):
    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "success": False,
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "Database tidak dapat dihubungi",
        },
    }


def test_health_statement_timeout_applies_only_to_the_probe(client, engine, monkeypatch, caplog):
    execute = psycopg.AsyncConnection.execute
    monkeypatch.setenv("PGOPTIONS", "-c application_name=p28a-health -c statement_timeout=1500")

    async def slow_probe(connection, query, *args, **kwargs):
        if query == "SELECT 1":
            settings = await execute(
                connection,
                "SELECT current_setting('statement_timeout'), current_setting('application_name')",
            )
            assert await settings.fetchone() == ("250ms", "p28a-health")
            query = "SELECT pg_sleep(1)"
        return await execute(connection, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.AsyncConnection, "execute", slow_probe)

    _assert_unavailable(client.get("/health"))
    assert any('"error_type": "QueryCanceled"' in record.getMessage() for record in caplog.records)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SHOW statement_timeout").scalar_one() == "1500ms"


def _async_health_client(state, *, raise_app_exceptions=True):
    async def app_with_lifespan_state(scope, receive, send):
        await app({**scope, "state": state.copy()}, receive, send)

    return httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=app_with_lifespan_state, raise_app_exceptions=raise_app_exceptions
        ),
        base_url="http://health.test",
    )


def test_health_rejects_probe_that_completes_past_deadline(engine, monkeypatch):
    execute = psycopg.AsyncConnection.execute

    async def exercise():
        loop = asyncio.get_running_loop()
        real_time = loop.time
        offset = 0.0

        async def complete_late(connection, query, *args, **kwargs):
            nonlocal offset
            cursor = await execute(connection, query, *args, **kwargs)
            if query == "SELECT 1":
                # Make the successful driver result ready as the HTTP timer expires.
                offset = 3.0
            return cursor

        with monkeypatch.context() as patch:
            patch.setattr(loop, "time", lambda: real_time() + offset)
            patch.setattr(psycopg.AsyncConnection, "execute", complete_late)
            async with app.router.lifespan_context(app) as state, _async_health_client(state) as client:
                response = await client.get("/health")
                assert offset == 3.0  # The real query succeeded before the clock advance.
                _assert_unavailable(response)

    asyncio.run(exercise())


def test_health_closes_connection_returned_at_deadline_without_sql(engine, monkeypatch):
    async def exercise():
        args, kwargs = engine.dialect.create_connect_args(engine.url)
        kwargs.update(connect_timeout=2, autocommit=True)
        async with await psycopg.AsyncConnection.connect(*args, **kwargs) as connection:
            loop = asyncio.get_running_loop()
            now = 0.0
            deadline = now + _HEALTH_DEADLINE_S
            returned = False
            attempted_sql = []

            async def connect(*args, **kwargs):
                nonlocal now, returned
                # The selector runs the queued shield callback before the newly
                # due timeout callback, so the probe resumes before cancellation.
                now = deadline
                returned = True
                return connection

            async def record_execute(_connection, query, *args, **kwargs):
                attempted_sql.append(query)
                raise psycopg.OperationalError("unexpected health SQL at the deadline")

            with monkeypatch.context() as patch:
                patch.setattr(loop, "time", lambda: now)
                patch.setattr(psycopg.AsyncConnection, "connect", connect)
                patch.setattr(psycopg.AsyncConnection, "execute", record_execute)
                async with app.router.lifespan_context(app) as state, _async_health_client(state) as client:
                    response = await client.get("/health")

            assert returned
            _assert_unavailable(response)
            assert connection.closed
            assert not attempted_sql

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(exercise())


@pytest.mark.parametrize("phase", ["connect", "query"])
def test_health_deadline_retains_slot_until_driver_cleanup(engine, monkeypatch, phase):
    real_connect = psycopg.AsyncConnection.connect
    real_execute = psycopg.AsyncConnection.execute
    real_close = psycopg.AsyncConnection.close

    async def exercise():
        entered, proceed, cleaning, release, cleaned = (asyncio.Event() for _ in range(5))
        connections = {}
        late_queries = []
        attempts = 0

        async def connect(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            attempt = attempts
            if phase == "connect" and attempt == 1:
                entered.set()
                await proceed.wait()
            connection = await real_connect(*args, **kwargs)
            cleanup.push_async_callback(real_close, connection)
            connections[attempt] = connection
            return connection

        async def execute(connection, query, *args, **kwargs):
            if connection is connections.get(1):
                if phase == "connect":
                    late_queries.append(query)
                elif query == "SELECT 1":
                    entered.set()
                    try:
                        await proceed.wait()
                    except asyncio.CancelledError:
                        cleaning.set()
                        await release.wait()
                        raise
            return await real_execute(connection, query, *args, **kwargs)

        async def close(connection):
            if phase == "connect" and connection is connections.get(1):
                cleaning.set()
                await release.wait()
            await real_close(connection)
            if connection is connections.get(1):
                cleaned.set()

        monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
        monkeypatch.setattr(psycopg.AsyncConnection, "execute", execute)
        monkeypatch.setattr(psycopg.AsyncConnection, "close", close)

        async with (
            AsyncExitStack() as cleanup,
            app.router.lifespan_context(app) as state,
            _async_health_client(state) as client,
        ):
            assert attempts == 0

            async def timed_health():
                start = perf_counter()
                response = await client.get("/health")
                return response, perf_counter() - start

            first = asyncio.create_task(timed_health())
            try:
                await asyncio.wait_for(entered.wait(), 1)
                busy, busy_elapsed = await asyncio.wait_for(timed_health(), 0.5)
                _assert_unavailable(busy)
                response, elapsed = await asyncio.wait_for(asyncio.shield(first), 3)
                _assert_unavailable(response)
                assert 2.4 <= elapsed < 3, elapsed  # Docker's HTTP check has a 3s socket timeout.

                if phase == "connect":
                    # The first HTTP request has returned, but its connect has not.
                    _assert_unavailable(await asyncio.wait_for(client.get("/health"), 1))
                    assert attempts == 1
                    proceed.set()

                await asyncio.wait_for(cleaning.wait(), 1)
                busy_cleaning, cleanup_elapsed = await asyncio.wait_for(timed_health(), 0.5)
                _assert_unavailable(busy_cleaning)
                assert attempts == 1 and not cleaned.is_set()
                print(
                    f"held {phase}: deadline {elapsed:.3f}s, "
                    f"busy {busy_elapsed:.3f}s, busy cleaning {cleanup_elapsed:.3f}s"
                )

                release.set()
                await asyncio.wait_for(cleaned.wait(), 1)
                assert connections[1].closed
                if phase == "connect":
                    assert not late_queries
                recovered = await asyncio.wait_for(client.get("/health"), 1)
                assert recovered.status_code == 200
                assert recovered.json() == {"status": "ok"}
                assert attempts == 2 and connections[2].closed
            finally:
                proceed.set()
                release.set()
                await asyncio.gather(first, return_exceptions=True)

    asyncio.run(exercise())


@pytest.mark.parametrize("stop", ["request", "lifespan"])
def test_health_shutdown_drains_probe_without_second_cancellation(engine, monkeypatch, stop):
    close_stream = CameraEventStream.aclose
    execute = psycopg.AsyncConnection.execute

    async def exercise():
        entered, proceed, cleaning, release, cleaned = (asyncio.Event() for _ in range(5))
        stream_closing = asyncio.Event()
        probe_connection = None

        async def held_query(connection, query, *args, **kwargs):
            nonlocal probe_connection
            if query != "SELECT 1":
                return await execute(connection, query, *args, **kwargs)
            probe_connection = connection
            cleanup.push_async_callback(psycopg.AsyncConnection.close, connection)
            entered.set()
            try:
                await proceed.wait()
            except asyncio.CancelledError:
                cleaning.set()
                await release.wait()
                cleaned.set()
                raise
            return await execute(connection, query, *args, **kwargs)

        async def observe_stream_close(stream):
            await close_stream(stream)
            stream_closing.set()

        monkeypatch.setattr(psycopg.AsyncConnection, "execute", held_query)
        monkeypatch.setattr(CameraEventStream, "aclose", observe_stream_close)

        async with AsyncExitStack() as cleanup, AsyncExitStack() as lifespan:
            state = await lifespan.enter_async_context(app.router.lifespan_context(app))
            async with _async_health_client(state) as client:
                async def shutdown_and_check():
                    await lifespan.aclose()
                    assert cleaned.is_set()
                    assert probe_connection is not None and probe_connection.closed

                request = asyncio.create_task(client.get("/health"))
                shutdown = None
                try:
                    await asyncio.wait_for(entered.wait(), 1)
                    if stop == "request":
                        request.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await asyncio.wait_for(asyncio.shield(request), 1)
                        await asyncio.wait_for(cleaning.wait(), 1)

                    shutdown = asyncio.create_task(shutdown_and_check())
                    await asyncio.wait_for(cleaning.wait(), 1)
                    await asyncio.wait_for(stream_closing.wait(), 1)

                    release.set()
                    await asyncio.wait_for(asyncio.shield(shutdown), 1)
                    if stop == "lifespan":
                        _assert_unavailable(await asyncio.wait_for(request, 1))
                finally:
                    proceed.set()
                    release.set()
                    await asyncio.wait({request}, timeout=1)
                    if shutdown is not None:
                        await asyncio.gather(shutdown, return_exceptions=True)

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("phase", "error_type"),
    [("connect", "OperationalError"), ("query", "QueryCanceled"), ("unexpected", "RuntimeError")],
)
def test_health_timely_failures_do_not_log_raw_asyncio_diagnostics(
    engine, monkeypatch, caplog, phase, error_type
):
    # Keep the marker visible even when asyncio truncates a task result's repr.
    marker = f"diag!{phase[0]}"
    caplog.set_level("WARNING", logger="asyncio")

    if phase == "connect":
        async def fail_connect(*_args, **_kwargs):
            raise psycopg.OperationalError(marker)

        monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail_connect)
    else:
        execute = psycopg.AsyncConnection.execute

        async def fail_probe_query(connection, query, *args, **kwargs):
            if query == "SELECT 1":
                if phase == "unexpected":
                    raise RuntimeError(marker) from psycopg.OperationalError(marker)
                raise psycopg.errors.QueryCanceled(marker)
            return await execute(connection, query, *args, **kwargs)

        monkeypatch.setattr(psycopg.AsyncConnection, "execute", fail_probe_query)

    async def exercise():
        asyncio.get_running_loop().slow_callback_duration = 0
        async with (
            app.router.lifespan_context(app) as state,
            _async_health_client(state, raise_app_exceptions=False) as client,
        ):
            return await client.get("/health")

    with asyncio.Runner(debug=True, loop_factory=asyncio.SelectorEventLoop) as runner:
        response = runner.run(exercise())

    if phase == "unexpected":
        assert response.status_code == 500
        assert response.json() == {
            "success": False,
            "error": {"code": "INTERNAL_ERROR", "message": "Terjadi kesalahan server"},
        }
    else:
        _assert_unavailable(response)
    assert any(
        record.name == "app.core.request_logging" and f'"error_type": "{error_type}"' in record.getMessage()
        for record in caplog.records
    )
    assert any(
        record.name == "asyncio" and record.getMessage().startswith("Executing ")
        for record in caplog.records
    )
    assert marker not in caplog.text


def test_health_does_not_log_late_connect_failure_in_asyncio_debug(engine, monkeypatch, caplog):
    marker = "private-late-connect-marker"
    monkeypatch.setattr("app.main._HEALTH_DEADLINE_S", 0.05)
    caplog.set_level("WARNING", logger="asyncio")

    async def exercise():
        release, failed = asyncio.Event(), asyncio.Event()

        async def fail_connect(*_args, **_kwargs):
            await release.wait()
            failed.set()
            raise psycopg.OperationalError(marker)

        monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail_connect)
        async with app.router.lifespan_context(app) as state, _async_health_client(state) as client:
            try:
                _assert_unavailable(await asyncio.wait_for(client.get("/health"), 1))
                loop = asyncio.get_running_loop()
                loop.set_debug(True)
                loop.slow_callback_duration = 0
            finally:
                release.set()
        assert failed.is_set()

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(exercise())
    assert marker not in caplog.text

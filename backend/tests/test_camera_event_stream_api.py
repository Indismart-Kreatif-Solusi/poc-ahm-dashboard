"""Authenticated event-count SSE: HTTP contract and stream lifecycle."""

import asyncio
import json
import time
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from typing import Never
from uuid import uuid4

import pytest
from c6_helpers import Clock, committed, committed_auth, master_rows
from c6_helpers import set_camera_online as _online
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.adapters.sse as sse_module
import app.routes.cameras as cameras_module
import app.services.camera_event_stream as stream_module
from app.adapters.sse import CameraEventStreamResponse
from app.database import get_session
from app.main import app
from app.services.camera_event_stream import CameraEventStream, Snapshot, Subscription

PATH = "/api/v1/cameras/event-counts"
STREAM = f"{PATH}/stream"
SCOPE = {
    "type": "http",
    "http_version": "1.1",
    "method": "GET",
    "path": STREAM,
    "raw_path": STREAM.encode(),
    "query_string": b"",
    "root_path": "",
    "scheme": "http",
    "headers": [],
    "client": ("testclient", 50000),
    "server": ("testserver", 80),
    "state": {},
}


# committed writers


def _execute(engine, statement: str, params: tuple = ()) -> None:
    with committed(engine) as connection:
        connection.exec_driver_sql(statement, params)
        connection.commit()


def _insert_detection(engine, master) -> None:
    with committed(engine) as connection:
        connection.exec_driver_sql(
            "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
            "VALUES ('people_flow', now(), %s, %s, 'IN')",
            (master.zone_id, master.camera_id),
        )
        connection.commit()


def _get(client: TestClient, headers: dict, zone_id: int | None = None) -> list:
    params = {} if zone_id is None else {"zone_id": zone_id}
    response = client.get(PATH, headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _await_data(events, client: TestClient, headers: dict, zone_id: int | None = None):
    """Read frames until one matches the live GET for this exact state."""
    expected = _get(client, headers, zone_id)
    deadline = time.monotonic() + 5
    for _ in range(8):
        frame = next(events)
        if frame["data"] == expected:
            return frame
        assert time.monotonic() < deadline, f"stream drifted from GET: {frame}"
    raise AssertionError(f"stream never matched GET: {expected}")


def _wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition was not reached"
        time.sleep(0.01)


# stream readers


def _events(lines):
    """Parse SSE frames, keeping the optional ``event:`` name with the data."""
    event: str | None = None
    data: list[str] = []

    def frame(payload: dict) -> dict:
        payload["event"] = event
        return payload

    for line in lines:
        if line == "":
            if data:
                yield frame(json.loads("\n".join(data)))
                event, data = None, []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event = line[len("event:") :].strip()
            continue
        if line.startswith("data:"):
            data.append(line[len("data:") :].lstrip())
    if data:
        yield frame(json.loads("\n".join(data)))


async def _idle_receive() -> Never:
    await asyncio.Event().wait()
    raise AssertionError("idle receive unexpectedly woke")


async def _wait_data(messages: list[dict], count: int, timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while len(_data(messages)) < count:
        assert loop.time() < deadline, (
            f"expected {count} data frames, saw {len(_data(messages))}"
        )
        await asyncio.sleep(0.01)


def _data(messages: list[dict]) -> list[bytes]:
    return [
        message["body"]
        for message in messages
        if message["type"] == "http.response.body" and b"data:" in message["body"]
    ]


class _ManualSubscription:
    """Test double with the same idempotent enter/exit contract as the stream."""

    def __init__(self, subscription: Subscription, delay: float = 0.0) -> None:
        self.subscription = subscription
        self.delay = delay
        self.admitted = asyncio.Event()
        self.released = asyncio.Event()
        self._entered = False

    async def __aenter__(self) -> Subscription:
        if self.delay:
            await asyncio.sleep(self.delay)
        self._entered = True
        self.admitted.set()
        return self.subscription

    async def __aexit__(self, *_exc) -> bool:
        if self._entered:
            self._entered = False
            self.released.set()
        return False


class _ManualStream:
    """A stream whose subscription the test drives by hand."""

    def __init__(self, *, engine: Engine | None = None, delay: float = 0.0) -> None:
        self.engine = engine
        self.validate_gate = None
        self.validate_semaphore = None
        self.context = _ManualSubscription(Subscription(zone_id=None, user_id=0), delay)
        self.refresh_calls: list[int | None] = []

    def subscribe(self, *, zone_id: int | None, user_id: int) -> _ManualSubscription:
        return self.context

    def refresh(self, zone_id: int | None) -> None:
        self.refresh_calls.append(zone_id)


class _SilentStream:
    """A stream that never publishes, for the pre-header token gate."""

    engine = None
    validate_gate = None
    validate_semaphore = None

    def subscribe(self, *, zone_id, user_id):
        return _silent_subscription()


@asynccontextmanager
async def _silent_subscription():
    yield Subscription(zone_id=None, user_id=0)


def _fast_adapter(monkeypatch, **overrides) -> None:
    """Inject short deadlines into the class the route constructs."""

    class FastResponse(CameraEventStreamResponse):
        def __init__(self, *args, **kwargs):
            for key, value in overrides.items():
                kwargs.setdefault(key, value)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(cameras_module, "CameraEventStreamResponse", FastResponse)


# fixtures


@pytest.fixture
def route_sessions() -> list[Session]:
    return []


@pytest.fixture
def stream_client(engine, route_sessions: list[Session]):
    """A client whose request sessions use real (non-savepoint) connections."""

    def real_session():
        with Session(engine, expire_on_commit=False) as session:
            route_sessions.append(session)
            yield session

    app.dependency_overrides[get_session] = real_session
    client = TestClient(app)
    client.__enter__()
    try:
        yield client
    finally:
        client.__exit__(None, None, None)
        app.dependency_overrides.pop(get_session, None)


# -- parity with today GET ----------------------------------------------


def test_snapshot_stream_matches_today_get(stream_client, engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        other_zone = master.add_zone()
        headers = auth.headers
        with (
            stream_client.stream("GET", STREAM, headers=headers) as unscoped,
            stream_client.stream(
                "GET", STREAM, headers=headers, params={"zone_id": master.zone_id}
            ) as scoped,
        ):
            assert unscoped.status_code == 200
            assert unscoped.headers["content-type"].startswith("text/event-stream")
            assert unscoped.headers["cache-control"] == "no-store, no-transform"
            assert unscoped.headers["x-accel-buffering"] == "no"
            unscoped_events = _events(unscoped.iter_lines())
            scoped_events = _events(scoped.iter_lines())

            unscoped_first = _await_data(unscoped_events, stream_client, headers)
            assert unscoped_first["event"] == "camera.event_counts.snapshot"
            assert unscoped_first["data"] == _get(stream_client, headers)
            scoped_first = _await_data(
                scoped_events, stream_client, headers, master.zone_id
            )
            assert scoped_first["event"] == "camera.event_counts.snapshot"
            assert scoped_first["data"] == _get(stream_client, headers, master.zone_id)

            # A direct INSERT adds to the count.
            _insert_detection(engine, master)
            inserted = _await_data(unscoped_events, stream_client, headers)
            assert inserted["data"] == _get(stream_client, headers)
            assert inserted["data"][0]["event_count"] == 1
            assert _await_data(scoped_events, stream_client, headers, master.zone_id)[
                "data"
            ] == _get(stream_client, headers, master.zone_id)

            # A rename changes the result without an INSERT.
            _execute(
                engine,
                "UPDATE cameras SET name = %s WHERE id = %s",
                ("Kamera Diganti", master.camera_id),
            )
            renamed = _await_data(unscoped_events, stream_client, headers)
            assert renamed["data"] == _get(stream_client, headers)
            assert renamed["data"][0]["camera"]["name"] == "Kamera Diganti"

            # Loss of heartbeat changes status, not the stored count.
            _execute(
                engine,
                "UPDATE cameras SET is_online = false WHERE id = %s",
                (master.camera_id,),
            )
            offline = _await_data(unscoped_events, stream_client, headers)
            assert offline["data"] == _get(stream_client, headers)
            assert offline["data"][0]["camera"]["status"] == "offline"
            assert offline["data"][0]["event_count"] == 1
            assert _await_data(scoped_events, stream_client, headers, master.zone_id)[
                "data"
            ] == _get(stream_client, headers, master.zone_id)

            # Move a camera that still owns detections in the old zone.
            _execute(
                engine,
                "UPDATE cameras SET zone_id = %s WHERE id = %s",
                (other_zone, master.camera_id),
            )
            moved = _await_data(unscoped_events, stream_client, headers)
            assert moved["data"] == _get(stream_client, headers)
            assert moved["data"][0]["zone"]["id"] == other_zone
            assert moved["data"][0]["event_count"] == 1
            historical = _await_data(
                scoped_events, stream_client, headers, master.zone_id
            )["data"]
            assert historical == _get(stream_client, headers, master.zone_id)
            assert historical[0]["zone"]["id"] == master.zone_id
            assert historical[0]["camera"]["status"] == "offline"
            assert historical[0]["event_count"] == 1

            # A write stamped with the old zone still dirties the old filter.
            _insert_detection(engine, master)
            updated = _await_data(
                scoped_events, stream_client, headers, master.zone_id
            )["data"]
            assert updated[0]["zone"]["id"] == master.zone_id
            assert updated[0]["event_count"] == 2

        with stream_client.stream(
            "GET", STREAM, headers=headers, params={"zone_id": other_zone}
        ) as new_zone:
            current = _await_data(
                _events(new_zone.iter_lines()), stream_client, headers, other_zone
            )["data"]
            assert current == _get(stream_client, headers, other_zone)
            assert current[0]["camera"]["status"] == "offline"
            assert current[0]["event_count"] == 0


# -- auth and query contract ---------------------------------------------


def test_stream_requires_valid_bearer(stream_client, engine):
    missing = stream_client.get(STREAM)
    invalid = stream_client.get(STREAM, headers={"Authorization": "Bearer bukan-token"})
    for response in (missing, invalid):
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert response.json()["error"]["code"] == "UNAUTHORIZED"

    with committed_auth(engine) as auth:
        auth.revoke()
        revoked = stream_client.get(STREAM, headers=auth.headers)

    assert revoked.status_code == 401
    assert revoked.headers["WWW-Authenticate"] == "Bearer"
    assert revoked.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"zone_id": "0"}, "zone_id"),
        ({"zone_id": "-1"}, "zone_id"),
        ({"zone_id": "2147483648"}, "zone_id"),
        ({"zone_id": "abc"}, "zone_id"),
        ({"period": "yesterday"}, "period"),
    ],
)
def test_stream_query_validation(stream_client, engine, params, field):
    with committed_auth(engine) as auth:
        response = stream_client.get(STREAM, headers=auth.headers, params=params)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == field


def test_unknown_zone_stream_is_404(stream_client, engine):
    with committed_auth(engine) as auth:
        response = stream_client.get(
            STREAM, headers=auth.headers, params={"zone_id": 999999}
        )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_token_expiry_while_waiting_sends_401_before_headers(
    stream_client, engine, monkeypatch
):
    monkeypatch.setattr("app.core.security.settings.ACCESS_TOKEN_EXPIRE_SECONDS", 2)
    with committed_auth(engine) as auth:
        stream_client.app_state["c6_stream"] = _SilentStream()
        response = stream_client.get(STREAM, headers=auth.headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


# -- unhealthy listener --------------------------------------------------


def test_unhealthy_stream_is_503_then_reopens_with_current_snapshot(
    stream_client, engine, monkeypatch
):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = stream_client.app_state["c6_stream"]

        async def refuse():
            raise RuntimeError("listener refused")

        with monkeypatch.context() as patch:
            patch.setattr(stream_module, "_READY_TIMEOUT_S", 0.2)
            patch.setattr(stream, "_open_listener", refuse)
            response = stream_client.get(STREAM, headers=auth.headers)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        _wait_until(lambda: stream.listener_pid is not None)
        _insert_detection(engine, master)
        with stream_client.stream("GET", STREAM, headers=auth.headers) as reopened:
            assert next(_events(reopened.iter_lines()))["data"] == _get(
                stream_client, auth.headers
            )


def test_listener_loss_after_headers_closes_and_reopens(stream_client, engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = stream_client.app_state["c6_stream"]
        with stream_client.stream("GET", STREAM, headers=auth.headers) as response:
            events = _events(response.iter_lines())
            assert next(events)["data"] == _get(stream_client, auth.headers)
            old_pid = stream.listener_pid
            assert old_pid is not None
            _execute(engine, "SELECT pg_terminate_backend(%s)", (old_pid,))
            assert list(events) == []  # EOF, no compensating event

        _insert_detection(engine, master)
        _wait_until(lambda: stream.listener_pid not in (None, old_pid))
        with stream_client.stream("GET", STREAM, headers=auth.headers) as reopened:
            assert next(_events(reopened.iter_lines()))["data"] == _get(
                stream_client, auth.headers
            )


# -- capacity and release ------------------------------------------------


def test_stream_enforces_per_user_limit_at_http_layer(stream_client, engine):
    with committed_auth(engine) as auth:
        managers = []
        try:
            for _ in range(4):
                manager = stream_client.stream("GET", STREAM, headers=auth.headers)
                manager.__enter__()
                managers.append(manager)
            fifth = stream_client.get(STREAM, headers=auth.headers)
        finally:
            for manager in managers:
                manager.__exit__(None, None, None)

    assert fifth.status_code == 429
    assert fifth.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_stream_releases_db_session_and_subscriber(
    stream_client, engine, monkeypatch, route_sessions
):
    counts = {"created": 0, "closed": 0}
    closed_ids: set[int] = set()

    class CountedSession(Session):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            counts["created"] += 1

        def close(self):
            if id(self) not in closed_ids:
                closed_ids.add(id(self))
                counts["closed"] += 1
            super().close()

    monkeypatch.setattr(sse_module, "Session", CountedSession)
    _fast_adapter(monkeypatch, recheck_s=0.05)
    with committed_auth(engine) as auth:
        stream = stream_client.app_state["c6_stream"]
        with stream_client.stream("GET", STREAM, headers=auth.headers) as response:
            events = _events(response.iter_lines())
            assert next(events)["success"] is True
            _wait_until(lambda: counts["created"] >= 1)
            assert stream._total == 1
            # The request session is closed before the adapter streams.
            assert route_sessions
            _wait_until(
                lambda: not any(session.in_transaction() for session in route_sessions)
            )

        _wait_until(lambda: counts["closed"] == counts["created"])
        _wait_until(lambda: stream._total == 0)
        _wait_until(lambda: stream._filters == {})


# -- adapter lifecycle (raw ASGI) ---------------------------------------


@pytest.mark.anyio
async def test_valid_recheck_keeps_stream_open(engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        messages: list[dict] = []
        task: asyncio.Task | None = None
        try:
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=auth.payload,
                keepalive_s=0.05,
                recheck_s=0.05,
                send_timeout_s=1,
                initial_timeout_s=2,
            )

            calls = 0
            original_validate = adapter._validate

            def counted_validate() -> None:
                nonlocal calls
                calls += 1
                original_validate()

            adapter._validate = counted_validate

            async def send(message):
                messages.append(message)

            task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
            await _wait_data(messages, 1)
            deadline = time.monotonic() + 2
            while calls < 2 and time.monotonic() < deadline:
                await asyncio.sleep(0.01)
            assert calls >= 2, "valid recheck never ran"
            assert not task.done()
            assert any(
                message["type"] == "http.response.body"
                and message["body"].startswith(b":")
                for message in messages
            ), "idle keepalive comment was not sent"

            _insert_detection(engine, master)
            await _wait_data(messages, 2)
            assert not task.done()
        finally:
            if task is not None:
                task.cancel()
                with suppress(BaseException):
                    await task
            await stream.aclose()


@pytest.mark.anyio
async def test_recheck_timeout_and_exception_fail_closed():
    stream = _ManualStream()
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"exp": time.time() + 60},
        validate_timeout_s=0.01,
    )

    def slow_validate() -> None:
        time.sleep(0.05)

    adapter._validate = slow_validate
    assert await adapter._recheck() is False

    def broken_validate() -> None:
        raise RuntimeError("validation unavailable")

    adapter._validate = broken_validate
    assert await adapter._recheck() is False


@pytest.mark.anyio
async def test_revoked_session_closes_idle_stream(engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        messages: list[dict] = []
        try:
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=auth.payload,
                keepalive_s=0.05,
                recheck_s=0.05,
                send_timeout_s=1,
                initial_timeout_s=2,
            )

            async def send(message):
                messages.append(message)

            task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
            await _wait_data(messages, 1)
            auth.revoke()
            await asyncio.wait_for(task, 5)

            assert len(_data(messages)) == 1
            assert stream._total == 0
            assert stream._filters == {}
        finally:
            await stream.aclose()


@pytest.mark.anyio
async def test_inactive_user_closes_idle_stream(engine):
    await _assert_user_change_closes_idle_stream(engine, reactivate=False)


@pytest.mark.anyio
async def test_account_generation_change_closes_idle_stream(engine):
    await _assert_user_change_closes_idle_stream(engine, reactivate=True)


async def _assert_user_change_closes_idle_stream(engine, *, reactivate):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        task = None
        messages: list[dict] = []
        try:
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=auth.payload,
                keepalive_s=0.05,
                recheck_s=0.05,
                send_timeout_s=1,
                initial_timeout_s=2,
                validate_timeout_s=1,
            )

            async def send(message):
                messages.append(message)

            task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
            await _wait_data(messages, 1)
            with committed(engine) as connection:
                connection.exec_driver_sql("SET LOCAL statement_timeout = '2s'")
                connection.exec_driver_sql(
                    "UPDATE users SET is_active = false WHERE id = %s", (auth.user_id,)
                )
                if reactivate:
                    connection.exec_driver_sql(
                        "UPDATE users SET is_active = true WHERE id = %s", (auth.user_id,)
                    )
                connection.commit()
            closed, _ = await asyncio.wait({task}, timeout=2)
            assert task in closed, "idle stream stayed open after the account changed"
            await task

            assert messages[-1] == {
                "type": "http.response.body", "body": b"", "more_body": False
            }
            assert len(_data(messages)) == 1
            assert stream._total == 0
        finally:
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            await stream.aclose()


@pytest.mark.anyio
async def test_expiry_stops_idle_stream(engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        messages: list[dict] = []
        try:
            # Start far from expiry so a cold listener/query cannot gate the
            # first frame; move `exp` behind `now` only after the first frame.
            payload = {**auth.payload, "exp": time.time() + 60}
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=payload,
                keepalive_s=0.05,
                recheck_s=30,
                send_timeout_s=1,
                initial_timeout_s=5,
            )

            async def send(message):
                messages.append(message)

            task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
            await _wait_data(messages, 1)
            payload["exp"] = time.time() + 0.25
            expired_at = time.monotonic()
            await asyncio.wait_for(task, 4)
            elapsed = time.monotonic() - expired_at

            assert elapsed < 2
            assert len(_data(messages)) == 1
            assert messages[-1]["more_body"] is False
            assert stream._total == 0
            assert stream._filters == {}
        finally:
            await stream.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("trigger", "status", "code"),
    [
        ("expiry", 401, "TOKEN_EXPIRED"),
        ("closed", 503, "SERVICE_UNAVAILABLE"),
    ],
)
async def test_first_snapshot_after_gate_closes_is_never_200(
    engine, trigger, status, code
):
    clock = Clock(datetime(2026, 1, 1, 3, tzinfo=UTC))
    stream = _ManualStream(engine=engine)
    subscription = stream.context.subscription
    messages: list[dict] = []
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={
            "sub": "1",
            "sid": str(uuid4()),
            "exp": clock.value.timestamp() + 60,
        },
        keepalive_s=1,
        recheck_s=1,
        send_timeout_s=1,
        initial_timeout_s=5,
        now=clock,
    )

    async def send(message):
        messages.append(message)

    task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
    await asyncio.wait_for(stream.context.admitted.wait(), 2)
    if trigger == "expiry":
        clock.value = clock.value + timedelta(seconds=61)
    else:
        subscription.closed.set()
    # The snapshot lands at/after the gate closed: it must not win a 200.
    subscription.snapshots.put_nowait(
        Snapshot(day=clock.value.date(), frame=b"data: {}\n\n")
    )
    await asyncio.wait_for(task, 2)

    assert messages[0]["type"] == "http.response.start"
    assert messages[0]["status"] == status
    assert json.loads(messages[-1]["body"])["error"]["code"] == code
    assert stream.context.released.is_set()


@pytest.mark.anyio
async def test_slow_admission_is_bounded_by_initial_timeout(engine):
    stream = _ManualStream(engine=engine, delay=5)
    messages: list[dict] = []
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"sub": "1", "sid": str(uuid4()), "exp": time.time() + 60},
        send_timeout_s=1,
        initial_timeout_s=0.2,
    )

    async def send(message):
        messages.append(message)

    started = time.monotonic()
    task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
    await asyncio.wait_for(task, 2)
    elapsed = time.monotonic() - started

    assert elapsed < 1.5
    assert messages[0]["status"] == 503
    assert json.loads(messages[-1]["body"])["error"]["code"] == "SERVICE_UNAVAILABLE"


@pytest.mark.anyio
async def test_pre_header_disconnect_returns_without_headers(engine):
    stream = _ManualStream(engine=engine)
    disconnect = asyncio.Event()
    messages: list[dict] = []
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"sub": "1", "sid": str(uuid4()), "exp": time.time() + 60},
        send_timeout_s=1,
        initial_timeout_s=5,
    )

    async def receive():
        await disconnect.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    task = asyncio.create_task(adapter(SCOPE, receive, send))
    await asyncio.wait_for(stream.context.admitted.wait(), 2)
    disconnect.set()
    await asyncio.wait_for(task, 2)

    assert messages == []
    assert stream.context.released.is_set()


@pytest.mark.anyio
async def test_blocked_send_times_out_and_releases_slot(engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        messages: list[dict] = []
        try:
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=auth.payload,
                keepalive_s=0.05,
                recheck_s=0.05,
                send_timeout_s=0.2,
                initial_timeout_s=2,
            )

            async def send(message):
                messages.append(message)
                if message["type"] == "http.response.body" and message["body"]:
                    await asyncio.Event().wait()  # never drained

            task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
            await asyncio.wait_for(task, 3)

            assert stream._total == 0
            assert stream._filters == {}
            assert len(_data(messages)) == 1
            assert messages[-1]["more_body"] is False
        finally:
            await stream.aclose()


@pytest.mark.anyio
async def test_closed_subscription_drops_pending_snapshot(engine):
    stream = _ManualStream(engine=engine)
    subscription = stream.context.subscription
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"sub": "1", "sid": str(uuid4()), "exp": time.time() + 60},
        keepalive_s=5,
        recheck_s=5,
        send_timeout_s=1,
        initial_timeout_s=2,
    )
    first = Snapshot(day=datetime.now(UTC).date(), frame=b"data: first\n\n")
    subscription.closed.set()
    subscription.snapshots.put_nowait(
        Snapshot(day=datetime.now(UTC).date(), frame=b"data: pending\n\n")
    )

    frames = [
        frame async for frame in adapter._body(subscription, first, asyncio.Event())
    ]

    assert frames == []


@pytest.mark.anyio
async def test_stale_day_snapshot_is_dropped_and_refresh_requested(engine):
    stream = _ManualStream(engine=engine)
    subscription = stream.context.subscription
    clock = Clock(datetime(2026, 1, 2, 3, tzinfo=UTC))
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"sub": "1", "sid": str(uuid4()), "exp": time.time() + 60},
        keepalive_s=0.01,
        recheck_s=5,
        send_timeout_s=1,
        initial_timeout_s=2,
        now=clock,
    )
    first = Snapshot(day=datetime(2026, 1, 1).date(), frame=b"data: stale\n\n")
    disconnected = asyncio.Event()

    frames = []
    async for frame in adapter._body(subscription, first, disconnected):
        frames.append(frame)
        break

    assert b"data:" not in frames[0]
    assert stream.refresh_calls == [None]


@pytest.mark.anyio
async def test_disconnect_closes_stream(engine):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        _online(engine, master.camera_id)
        stream = CameraEventStream(engine)
        messages: list[dict] = []
        try:
            adapter = CameraEventStreamResponse(
                stream,
                zone_id=None,
                user_id=auth.user_id,
                access_payload=auth.payload,
                keepalive_s=5,
                recheck_s=5,
                send_timeout_s=1,
                initial_timeout_s=2,
            )

            first_frame = asyncio.Event()

            async def receive():
                # Deliver the disconnect only after the stream is established;
                # a fixed sleep races a slow admission into the pre-header gate.
                await first_frame.wait()
                return {"type": "http.disconnect"}

            async def send(message):
                messages.append(message)
                if (
                    message["type"] == "http.response.body"
                    and b"data:" in message["body"]
                ):
                    first_frame.set()

            task = asyncio.create_task(adapter(SCOPE, receive, send))
            await asyncio.wait_for(task, 4)

            assert len(_data(messages)) == 1
            assert stream._total == 0
        finally:
            await stream.aclose()

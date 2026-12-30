"""Authenticated event-count SSE: HTTP contract and stream lifecycle."""

import asyncio
import gc
import json
import time
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from threading import Timer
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
from app.core.time import wib_day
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


@asynccontextmanager
async def _live_request(
    stream, auth, *, zone_id=None, path=STREAM, hold_eof=None, state_key="c6_stream"
):
    messages: list[dict] = []
    scope = {
        **SCOPE,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"" if zone_id is None else f"zone_id={zone_id}".encode(),
        "headers": [(b"authorization", f"Bearer {auth.token}".encode())],
        "state": {state_key: stream},
    }
    request_sent = False

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return await _idle_receive()

    async def send(message):
        messages.append(message)
        if (
            hold_eof is not None
            and message["type"] == "http.response.body"
            and not message.get("more_body")
        ):
            await hold_eof.wait()

    task = asyncio.create_task(app(scope, receive, send))
    try:
        yield task, messages
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def _snapshot_data(messages: list[dict]) -> list[list[dict]]:
    return [
        event["data"]
        for event in _events(b"".join(_data(messages)).decode().splitlines())
    ]


async def _assert_response(request, status, code):
    task, messages = request
    await asyncio.wait_for(task, 5)
    assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [
        status
    ]
    body = json.loads(messages[-1]["body"])
    assert body["success"] is False
    assert body["error"]["code"] == code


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
        assert not self._entered, "manual subscription slot is still occupied"
        self.released.clear()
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

    def __init__(
        self,
        *,
        engine: Engine | None = None,
        delay: float = 0.0,
        zone_id: int | None = None,
    ) -> None:
        self.engine = engine
        self.validate_gate = None
        self.validate_semaphore = None
        self.context = _ManualSubscription(Subscription(zone_id=zone_id, user_id=0), delay)
        self.refreshed = asyncio.Event()
        self.refresh_calls: list[int | None] = []

    def subscribe(self, *, zone_id: int | None, user_id: int) -> _ManualSubscription:
        return self.context

    def refresh(self, zone_id: int | None) -> None:
        self.refresh_calls.append(zone_id)
        self.refreshed.set()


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


@pytest.mark.anyio
@pytest.mark.parametrize(
    "invalidate",
    [
        pytest.param("DELETE FROM zones WHERE id = %s", id="deleted-empty-zone"),
        pytest.param(
            "UPDATE zones SET is_active = false WHERE id = %s", id="deactivated-zone"
        ),
    ],
)
async def test_committed_zone_invalidation_ends_only_its_stream(
    engine, monkeypatch, invalidate
):
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 3)
    clock = Clock(datetime(2026, 1, 1, 3, tzinfo=UTC))
    _fast_adapter(monkeypatch, now=clock, keepalive_s=60, send_timeout_s=20)
    with master_rows(engine) as master, committed_auth(engine) as auth:
        empty_zone = master.add_zone()
        stream = CameraEventStream(engine, now=clock)
        hold_eof = asyncio.Event()
        async with AsyncExitStack() as requests:
            requests.push_async_callback(stream.aclose)
            target_task, target = await requests.enter_async_context(
                _live_request(stream, auth, zone_id=empty_zone, hold_eof=hold_eof)
            )
            _, unfiltered = await requests.enter_async_context(
                _live_request(stream, auth)
            )
            _, other = await requests.enter_async_context(
                _live_request(stream, auth, zone_id=master.zone_id)
            )
            await asyncio.gather(*(_wait_data(m, 1) for m in (target, unfiltered, other)))
            assert target[0]["status"] == 200
            assert _snapshot_data(target) == [[]]

            # Prove a fresh snapshot still sees the zone while the write is pending.
            with committed(engine) as connection:
                connection.exec_driver_sql(invalidate, (empty_zone,))
                stream.refresh(empty_zone)
                await _wait_data(target, 2)
                assert _snapshot_data(target) == [[], []]
                connection.rollback()

            _execute(engine, invalidate, (empty_zone,))
            async with asyncio.timeout(5):
                while target[-1].get("more_body") is not False:
                    await asyncio.sleep(0.01)
            assert target[-1]["body"] == b""
            assert _snapshot_data(target) == [[], []]
            starts = [m["status"] for m in target if m["type"] == "http.response.start"]
            assert starts == [200]
            for path in (PATH, STREAM):
                async with _live_request(
                    stream, auth, zone_id=empty_zone, path=path
                ) as request:
                    await _assert_response(request, 404, "NOT_FOUND")

            # EOF is held at the transport, so its context must still own a slot.
            async with _live_request(stream, auth) as request:
                await _assert_response(request, 429, "TOO_MANY_REQUESTS")

            if invalidate.startswith("UPDATE"):
                # An active filter can reopen even while the old context is exiting.
                _execute(
                    engine,
                    "UPDATE zones SET is_active = true WHERE id = %s",
                    (empty_zone,),
                )
                with committed_auth(engine) as replacement:
                    async with _live_request(
                        stream, replacement, zone_id=empty_zone
                    ) as (_, reopened):
                        await _wait_data(reopened, 1)
                        assert reopened[0]["status"] == 200
                        assert _snapshot_data(reopened)[0] == []
                        hold_eof.set()
                        await asyncio.wait_for(target_task, 5)
                        _execute(
                            engine,
                            "INSERT INTO cameras (zone_id, code, name, stream_url, is_online) "
                            "VALUES (%s, %s, 'Reopened camera', 'rtsp://camera.local/c6', false)",
                            (empty_zone, f"CAM-{uuid4().hex[:8]}"),
                        )
                        async with asyncio.timeout(5):
                            while not _snapshot_data(reopened)[-1]:
                                await asyncio.sleep(0.01)
                        rows = _snapshot_data(reopened)[-1]
                        assert rows[0]["camera"]["name"] == "Reopened camera"

            hold_eof.set()
            await asyncio.wait_for(target_task, 5)
            _execute(
                engine,
                "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
                "VALUES ('people_flow', %s, %s, %s, 'IN')",
                (clock.value - timedelta(minutes=1), master.zone_id, master.camera_id),
            )
            async with asyncio.timeout(5):
                while not all(
                    any(
                        row["camera"]["id"] == master.camera_id
                        and row["event_count"] == 1
                        for row in _snapshot_data(messages)[-1]
                    )
                    for messages in (unfiltered, other)
                ):
                    await asyncio.sleep(0.01)

            async with _live_request(
                stream, auth, zone_id=master.zone_id
            ) as (_, reused):
                await _wait_data(reused, 1)
                assert reused[0]["status"] == 200
                assert _snapshot_data(reused)[0][0]["event_count"] == 1


@pytest.mark.anyio
@pytest.mark.parametrize("outcome", ["not-found", "expired", "wib-rollover"])
async def test_zone_invalidated_after_admission_before_first_snapshot(
    engine, monkeypatch, outcome
):
    with master_rows(engine) as master, committed_auth(engine) as auth:
        midnight = datetime(2026, 1, 1, 17, tzinfo=UTC)
        read_clock = Clock(midnight - timedelta(seconds=1))
        stream = CameraEventStream(engine, now=read_clock)
        clock = Clock(datetime.now(UTC))
        _fast_adapter(monkeypatch, now=clock)
        ready_to_read = asyncio.Event()
        allow_read = asyncio.Event()
        original_pass = stream._run_pass

        async def wait_before_read():
            ready_to_read.set()
            await allow_read.wait()
            await original_pass()

        monkeypatch.setattr(stream, "_run_pass", wait_before_read)
        if outcome == "wib-rollover":
            original_read = stream._read_rows

            def read_across_midnight(zone_id, as_of):
                result = original_read(zone_id, as_of)
                if as_of < midnight:
                    _execute(
                        engine,
                        "UPDATE zones SET is_active = true WHERE id = %s",
                        (master.zone_id,),
                    )
                    read_clock.value = midnight
                return result

            monkeypatch.setattr(stream, "_read_rows", read_across_midnight)
        try:
            async with _live_request(stream, auth, zone_id=master.zone_id) as request:
                await asyncio.wait_for(ready_to_read.wait(), 5)
                _execute(
                    engine,
                    "UPDATE zones SET is_active = false WHERE id = %s",
                    (master.zone_id,),
                )
                if outcome == "expired":
                    clock.value = datetime.fromtimestamp(auth.payload["exp"], UTC)
                allow_read.set()
                status, code = (
                    (401, "TOKEN_EXPIRED") if outcome == "expired" else (404, "NOT_FOUND")
                )
                await _assert_response(request, status, code)
                assert stream._total == 0
        finally:
            await stream.aclose()


def test_zone_check_counts_and_deadline_share_a_snapshot(engine, monkeypatch):
    with master_rows(engine) as master:
        _execute(
            engine,
            "UPDATE cameras SET name = 'Original name' WHERE id = %s",
            (master.camera_id,),
        )
        as_of = datetime(2026, 1, 1, 3, tzinfo=UTC)
        original_counts = stream_module.camera_event_counts

        def commit_before_counts(session, **kwargs):
            # Zone validation has succeeded; commit an incompatible newer state.
            with committed(engine) as connection:
                connection.exec_driver_sql(
                    "UPDATE zones SET is_active = false WHERE id = %(zone_id)s",
                    master.params,
                )
                connection.exec_driver_sql(
                    "UPDATE cameras SET name = 'Renamed' WHERE id = %(camera_id)s",
                    master.params,
                )
                connection.exec_driver_sql(
                    "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
                    "VALUES ('people_flow', %(future)s, %(zone_id)s, %(camera_id)s, 'IN')",
                    {**master.params, "future": as_of + timedelta(minutes=1)},
                )
                connection.commit()
            return original_counts(session, **kwargs)

        monkeypatch.setattr(stream_module, "camera_event_counts", commit_before_counts)
        stream = CameraEventStream(engine)
        result = stream._read_rows(master.zone_id, as_of)
        assert isinstance(result, tuple)
        rows, deadline = result
        assert rows[0]["camera"]["name"] == "Original name"
        assert deadline is None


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


@pytest.fixture
async def cold_stream(engine, monkeypatch):
    stream = CameraEventStream(engine)
    listener_gate = asyncio.Event()
    reservations = asyncio.Queue()
    tasks = []
    open_listener = stream._open_listener
    ensure_ready = stream._ensure_ready

    async def open_when_allowed():
        await listener_gate.wait()
        return await open_listener()

    async def observe_reservation():
        # _admit reserves both slots before entering _ensure_ready.
        reservations.put_nowait(None)
        await ensure_ready()

    def start(receive=_idle_receive, *, user_id=1, on_send=None, **kwargs):
        messages = []

        async def send(message):
            messages.append(message)
            if on_send is not None:
                await on_send(message)

        response = CameraEventStreamResponse(
            stream, zone_id=None, user_id=user_id, access_payload={}, **kwargs
        )
        task = asyncio.create_task(response(SCOPE, receive, send))
        tasks.append(task)
        return task, messages

    monkeypatch.setattr(stream, "_open_listener", open_when_allowed)
    monkeypatch.setattr(stream, "_ensure_ready", observe_reservation)
    try:
        yield stream, listener_gate, reservations, start
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await stream.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("cause", ["disconnect", "receive-error", "cancel"])
async def test_cold_admission_releases_only_departing_request(
    cold_stream, monkeypatch, cause
):
    stream, listener_gate, reservations, start = cold_stream
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 2)
    monkeypatch.setattr(stream_module, "MAX_STREAMS", 3)
    depart = asyncio.Event()
    watcher_stopped = asyncio.Event()
    survivors_depart = asyncio.Event()

    async def receive_departing():
        try:
            await depart.wait()
            if cause == "receive-error":
                raise OSError("client transport closed")
            return {"type": "http.disconnect"}
        finally:
            watcher_stopped.set()

    async def receive_surviving():
        await survivors_depart.wait()
        return {"type": "http.disconnect"}

    departing, departing_messages = start(receive_departing)
    survivor, survivor_messages = start(receive_surviving)
    for _ in range(2):
        await asyncio.wait_for(reservations.get(), 1)
    listener = stream._listener_task
    assert listener is not None and not listener.done()

    rejected, messages = start()
    await asyncio.wait_for(asyncio.shield(rejected), 1)
    assert messages[0]["status"] == 429
    assert json.loads(messages[-1]["body"])["error"]["code"] == "TOO_MANY_REQUESTS"

    other_user, _ = start(user_id=2)
    await asyncio.wait_for(reservations.get(), 1)
    rejected, messages = start(user_id=3)
    await asyncio.wait_for(asyncio.shield(rejected), 1)
    assert messages[0]["status"] == 503
    assert json.loads(messages[-1]["body"])["error"]["message"] == (
        "Kapasitas stream proses penuh"
    )

    if cause == "cancel":
        departing.cancel()
    else:
        depart.set()
    done, _ = await asyncio.wait({departing}, timeout=1)
    assert departing in done, "departing ASGI request was still waiting for LISTEN"
    if cause == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await departing
    else:
        await departing
    assert departing_messages == []
    assert watcher_stopped.is_set()
    assert not survivor.done() and survivor_messages == []
    assert (stream._total, stream._per_user) == (2, {1: 1, 2: 1})

    replacement, replacement_messages = start(receive_surviving)
    await asyncio.wait_for(reservations.get(), 1)
    assert (stream._total, stream._per_user) == (3, {1: 2, 2: 1})
    assert not listener_gate.is_set() and stream.listener_pid is None
    assert stream._listener_task is listener and not listener.done()

    listener_gate.set()
    for messages in (survivor_messages, replacement_messages):
        await _wait_data(messages, 1)
        assert messages[0]["status"] == 200
        snapshot = next(_events(_data(messages)[0].decode().splitlines()))
        assert snapshot["event"] == "camera.event_counts.snapshot"
        assert snapshot["success"] is True
        assert isinstance(snapshot["data"], list)
    assert stream._listener_task is listener and stream.listener_pid is not None

    survivors_depart.set()
    done, pending = await asyncio.wait({survivor, replacement}, timeout=1)
    assert not pending, "surviving clients did not close"
    await asyncio.gather(*done)
    assert (stream._total, stream._per_user) == (1, {2: 1})
    other_user.cancel()
    with pytest.raises(asyncio.CancelledError):
        await other_user
    assert (stream._total, stream._per_user) == (0, {})


@pytest.mark.anyio
@pytest.mark.parametrize("outcome", ["admitted", "rejected"])
async def test_disconnect_wins_over_completed_cold_admission(
    cold_stream, monkeypatch, outcome
):
    stream, listener_gate, reservations, start = cold_stream
    disconnect = asyncio.Event()
    both_done = asyncio.Event()
    loop = asyncio.get_running_loop()
    wait = asyncio.wait
    reported = []
    previous_handler = loop.get_exception_handler()
    context_type = stream_module._SubscriptionContext
    exit_context = context_type.__aexit__
    exits = 0

    async def wait_for_both(tasks, **kwargs):
        if asyncio.current_task() is task and not both_done.is_set():
            # Unlike gather or await, wait does not retrieve the entry error.
            done, pending = await wait(tasks, timeout=2)
            assert len(done) == 2 and not pending
            both_done.set()
            return done, pending
        return await wait(tasks, **kwargs)

    async def receive():
        await disconnect.wait()
        return {"type": "http.disconnect"}

    async def count_exit(context, *exc):
        nonlocal exits
        exits += 1
        return await exit_context(context, *exc)

    monkeypatch.setattr(asyncio, "wait", wait_for_both)
    monkeypatch.setattr(context_type, "__aexit__", count_exit)
    loop.set_exception_handler(lambda _loop, context: reported.append(context))
    try:
        task, messages = start(receive)
        await asyncio.wait_for(reservations.get(), 1)
        if outcome == "admitted":
            listener_gate.set()
        else:
            # Real service shutdown rejects and rolls back the reserved slot.
            await stream.aclose()
        disconnect.set()
        await asyncio.wait_for(asyncio.shield(task), 3)
        gc.collect()
    finally:
        loop.set_exception_handler(previous_handler)

    assert both_done.is_set()
    assert messages == []
    assert exits == (1 if outcome == "admitted" else 0)
    assert reported == []
    assert (stream._total, stream._per_user, stream._filters) == (0, {}, {})


@pytest.mark.anyio
async def test_shutdown_during_cold_admission_returns_503(cold_stream):
    stream, listener_gate, reservations, start = cold_stream
    task, messages = start()
    await asyncio.wait_for(reservations.get(), 1)
    await stream.aclose()
    await asyncio.wait_for(asyncio.shield(task), 1)

    assert not listener_gate.is_set()
    assert messages[0]["status"] == 503
    assert json.loads(messages[-1]["body"])["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert (stream._total, stream._per_user) == (0, {})


@pytest.mark.anyio
async def test_listener_startup_failure_returns_503_then_recovers(
    cold_stream, monkeypatch
):
    stream, listener_gate, reservations, start = cold_stream
    monkeypatch.setattr(stream_module, "_READY_TIMEOUT_S", 0.2)
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 1)
    open_when_allowed = stream._open_listener
    attempts = 0

    async def refuse_once():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("listener connection refused")
        return await open_when_allowed()

    monkeypatch.setattr(stream, "_open_listener", refuse_once)
    failed, messages = start()
    await asyncio.wait_for(reservations.get(), 1)
    await asyncio.wait_for(asyncio.shield(failed), 1)
    assert attempts >= 1 and not listener_gate.is_set()
    assert messages[0]["status"] == 503
    assert json.loads(messages[-1]["body"])["error"]["message"] == (
        "Listener stream belum siap"
    )
    assert (stream._total, stream._per_user) == (0, {})

    disconnect = asyncio.Event()

    async def receive():
        await disconnect.wait()
        return {"type": "http.disconnect"}

    async def stop_after_snapshot(message):
        if message.get("body", b"").startswith(b"event: camera.event_counts.snapshot"):
            disconnect.set()

    listener_gate.set()
    await asyncio.wait_for(stream._ready.wait(), 2)
    recovered, messages = start(receive, on_send=stop_after_snapshot)
    await asyncio.wait_for(asyncio.shield(recovered), 2)
    assert attempts == 2 and stream.listener_pid is not None
    assert messages[0]["status"] == 200
    assert _data(messages)
    assert (stream._total, stream._per_user) == (0, {})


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
async def test_first_snapshot_after_gate_closes_is_never_200(trigger, status, code):
    clock = Clock(datetime(2026, 1, 1, 3, tzinfo=UTC))
    stream = _ManualStream()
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
        _snapshot_at(clock.value, b"data: {}\n\n")
    )
    await asyncio.wait_for(task, 2)

    assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [
        status
    ]
    if status == 401:
        assert (b"www-authenticate", b"Bearer") in messages[0]["headers"]
    assert json.loads(messages[-1]["body"])["error"]["code"] == code
    assert stream.context.released.is_set()


@pytest.fixture(
    params=[timedelta(seconds=1), timedelta(seconds=-1)], ids=["rollover", "rewind"]
)
def cutover(request):
    before = datetime(2026, 1, 1, 16, 59, 59, tzinfo=UTC)
    # A one-second advance enters Jan 2 WIB while it is still Jan 1 UTC.
    return before, before + request.param


def _snapshot_at(as_of: datetime, frame: bytes) -> Snapshot:
    return Snapshot(day=wib_day(as_of), as_of=as_of, frame=frame)


@pytest.mark.anyio
async def test_stale_snapshot_before_headers_waits_for_replacement(cutover):
    before, after = cutover
    clock = Clock(before)
    stream = _ManualStream(zone_id=7)
    subscription = stream.context.subscription
    subscription.snapshots.put_nowait(_snapshot_at(before, b"data: stale\n\n"))
    clock.value = after
    fresh = _snapshot_at(after, b"data: fresh\n\n")
    adapter = CameraEventStreamResponse(
        stream, zone_id=7, user_id=1, access_payload={}, now=clock
    )
    messages: list[dict] = []

    async def send(message):
        messages.append(message)
        if message.get("body") == fresh.frame:
            subscription.closed.set()

    task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
    try:
        await asyncio.wait_for(stream.refreshed.wait(), 1)
        assert messages == []
        assert stream.refresh_calls == [7]
        subscription.snapshots.put_nowait(fresh)
        await asyncio.wait_for(task, 1)
        assert messages[0]["status"] == 200
        assert _data(messages) == [fresh.frame]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "age", [timedelta(0), timedelta(hours=12)], ids=["equal", "older"]
)
async def test_same_day_snapshot_at_or_before_cutoff_is_sent(age):
    now = datetime(2026, 1, 2, 10, tzinfo=UTC)
    stream = _ManualStream(zone_id=7)
    subscription = stream.context.subscription
    snapshot = _snapshot_at(now - age, b"data: valid\n\n")
    subscription.snapshots.put_nowait(snapshot)
    adapter = CameraEventStreamResponse(
        stream, zone_id=7, user_id=1, access_payload={}, now=Clock(now)
    )
    messages: list[dict] = []

    async def send(message):
        messages.append(message)
        if message.get("body") == snapshot.frame:
            subscription.closed.set()

    await asyncio.wait_for(adapter(SCOPE, _idle_receive, send), 1)
    assert messages[0]["status"] == 200
    assert _data(messages) == [snapshot.frame]
    assert stream.refresh_calls == []


@pytest.mark.anyio
async def test_continual_stale_snapshots_share_initial_deadline(monkeypatch):
    now = datetime(2026, 1, 2, 3, tzinfo=UTC)
    stream = _ManualStream(zone_id=7)
    subscription = stream.context.subscription
    stale = _snapshot_at(now + timedelta(seconds=1), b"data: stale\n\n")
    fresh = _snapshot_at(now, b"data: fresh\n\n")
    subscription.snapshots.put_nowait(stale)
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=7,
        user_id=1,
        access_payload={},
        now=Clock(now),
        initial_timeout_s=10,
    )
    messages: list[dict] = []
    loop = asyncio.get_running_loop()
    monotonic = loop.time()
    enter = stream.context.__aenter__
    refresh = stream.refresh
    # After six seconds of admission: stale at t=6 and t=9, fresh at t=11.
    # Restarting the budget at admission or a replacement would allow the 200.
    replacements = iter(((3, stale), (2, fresh)))

    async def admit():
        nonlocal monotonic
        monotonic += 6
        return await enter()

    def publish_replacement(zone_id):
        nonlocal monotonic
        refresh(zone_id)
        elapsed, replacement = next(replacements)
        monotonic += elapsed
        subscription.snapshots.put_nowait(replacement)

    monkeypatch.setattr(stream.context, "__aenter__", admit)
    monkeypatch.setattr(stream, "refresh", publish_replacement)

    async def send(message):
        messages.append(message)
        assert message.get("status") != 200, "the initial deadline was restarted"

    with monkeypatch.context() as patch:
        patch.setattr(loop, "time", lambda: monotonic)
        task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
        # This watchdog uses real time even while the asyncio clock is frozen.
        watchdog = Timer(
            5, loop.call_soon_threadsafe, args=(task.cancel, "SSE deadline watchdog")
        )
        watchdog.start()
        try:
            await task
        finally:
            watchdog.cancel()
            watchdog.join()

    assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [503]
    assert json.loads(messages[-1]["body"])["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert stream.refresh_calls == [7, 7]
    assert stream.context.released.is_set()


@pytest.mark.anyio
@pytest.mark.parametrize("race", ["expiry", "disconnect", "expired-rejection"])
async def test_preheader_deadline_respects_expiry_or_disconnect(monkeypatch, race):
    clock = Clock(datetime(2026, 1, 2, 3, tzinfo=UTC))
    expires = clock.value + timedelta(seconds=60)
    stream = _ManualStream()
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"exp": expires.timestamp()},
        initial_timeout_s=0.05,
        now=clock,
    )
    messages: list[dict] = []
    admitting = asyncio.Event()

    async def admit():
        admitting.set()
        if race == "expired-rejection":
            clock.value = expires
            raise stream_module._too_many()
        try:
            await asyncio.Event().wait()
        finally:
            if race == "expiry":
                clock.value = expires

    async def receive():
        if race == "disconnect":
            await admitting.wait()
            return {"type": "http.disconnect"}
        return await _idle_receive()

    async def send(message):
        messages.append(message)

    monkeypatch.setattr(stream.context, "__aenter__", admit)
    await asyncio.wait_for(adapter(SCOPE, receive, send), 1)
    if race == "disconnect":
        assert messages == []
        return
    assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [401]
    assert (b"www-authenticate", b"Bearer") in messages[0]["headers"]
    assert json.loads(messages[-1]["body"])["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.anyio
async def test_slow_admission_is_bounded_by_initial_timeout(cold_stream, monkeypatch):
    stream, listener_gate, reservations, start = cold_stream
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 1)
    sending_error = asyncio.Event()
    drain = asyncio.Event()
    reserved_at_error = None

    async def hold_error(message):
        nonlocal reserved_at_error
        if message["type"] == "http.response.start":
            reserved_at_error = (stream._total, stream._per_user.get(1))
            sending_error.set()
            await drain.wait()

    task, messages = start(on_send=hold_error, initial_timeout_s=0.2)
    await asyncio.wait_for(reservations.get(), 1)
    await asyncio.wait_for(sending_error.wait(), 1)
    assert messages[0]["status"] == 503
    assert not task.done() and not listener_gate.is_set()
    assert reserved_at_error == (0, None)

    replacement, _ = start()
    await asyncio.wait_for(reservations.get(), 1)
    assert not replacement.done() and stream.listener_pid is None
    assert (stream._total, stream._per_user) == (1, {1: 1})
    drain.set()
    await asyncio.wait_for(asyncio.shield(task), 1)
    assert json.loads(messages[-1]["body"])["error"]["code"] == "SERVICE_UNAVAILABLE"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("timing", "status", "code"),
    [
        ("timer-fired", 429, "TOO_MANY_REQUESTS"),
        ("callback-lag", 429, "TOO_MANY_REQUESTS"),
        ("late-rejection", 503, "SERVICE_UNAVAILABLE"),
    ],
)
async def test_cold_capacity_rejection_respects_its_completion_deadline(
    cold_stream, monkeypatch, timing, status, code
):
    stream, listener_gate, reservations, start = cold_stream
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 1)
    survivor, survivor_messages = start()
    await asyncio.wait_for(reservations.get(), 1)

    loop = asyncio.get_running_loop()
    clock = loop.time
    wait = asyncio.wait
    admit = stream._admit
    rejection_task = None
    entry_done = False
    timer_fired = False
    initial_timeout_s = 0.25 if timing == "timer-fired" else 5

    async def observe_rejection(zone_id, user_id):
        nonlocal rejection_task
        rejection_task = asyncio.current_task()
        return await admit(zone_id, user_id)

    def admission_clock():
        current = asyncio.current_task(loop=loop)
        if (entry_done and current is task) or (
            timing == "late-rejection" and current is not None and current is rejection_task
        ):
            return clock() + 10
        return clock()

    async def wait_after_rejection(tasks, **kwargs):
        nonlocal entry_done, timer_fired
        done, pending = await wait(tasks, **kwargs)
        if asyncio.current_task() is task:
            assert done == {rejection_task} and len(pending) == 1
            assert clock() < earliest_deadline
            entry_done = True
            if timing == "timer-fired":
                # Do not return the completed rejection until the real outer
                # timeout fires while selection is gated here.
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    timer_fired = True
                    raise
        return done, pending

    monkeypatch.setattr(stream, "_admit", observe_rejection)
    monkeypatch.setattr(asyncio, "wait", wait_after_rejection)
    monkeypatch.setattr(loop, "time", admission_clock)
    earliest_deadline = clock() + initial_timeout_s
    task, messages = start(initial_timeout_s=initial_timeout_s)
    await asyncio.wait_for(asyncio.shield(task), 1)

    assert entry_done and timer_fired == (timing == "timer-fired")
    assert messages[0]["status"] == status
    assert json.loads(messages[-1]["body"])["error"]["code"] == code
    assert not listener_gate.is_set() and stream.listener_pid is None
    assert not survivor.done() and survivor_messages == []
    assert (stream._total, stream._per_user) == (1, {1: 1})


@pytest.mark.anyio
async def test_late_cold_admission_releases_before_timeout_response(
    cold_stream, monkeypatch
):
    stream, listener_gate, reservations, start = cold_stream
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 1)
    loop = asyncio.get_running_loop()
    clock = loop.time
    wait = asyncio.wait
    sending_error = asyncio.Event()
    drain = asyncio.Event()
    disconnect = asyncio.Event()
    disconnected = asyncio.Event()
    late = False
    reserved_at_error = None

    def admission_clock():
        # Model a delayed timer callback: only the parent sees the elapsed
        # deadline at selection, without shifting the service/scheduler clocks.
        if late and asyncio.current_task(loop=loop) is task:
            return clock() + 10
        return clock()

    async def wait_for_late_entry(tasks, **kwargs):
        nonlocal late
        done, pending = await wait(tasks, **kwargs)
        if asyncio.current_task() is task and not late:
            assert len(done) == 1 and len(pending) == 1
            assert (stream._total, len(stream._filters[None])) == (1, 1)
            late = True
        return done, pending

    async def receive():
        await disconnect.wait()
        disconnected.set()
        return {"type": "http.disconnect"}

    async def hold_error(message):
        nonlocal reserved_at_error
        if message["type"] == "http.response.start":
            reserved_at_error = (stream._total, stream._per_user.get(1))
            sending_error.set()
            await drain.wait()

    monkeypatch.setattr(asyncio, "wait", wait_for_late_entry)
    monkeypatch.setattr(loop, "time", admission_clock)
    task, messages = start(receive, on_send=hold_error, initial_timeout_s=5)
    await asyncio.wait_for(reservations.get(), 1)
    listener_gate.set()
    await asyncio.wait_for(sending_error.wait(), 2)
    assert late
    assert messages[0]["status"] == 503
    assert not task.done()
    assert reserved_at_error == (0, None)

    replacement, replacement_messages = start()
    await asyncio.wait_for(reservations.get(), 1)
    await _wait_data(replacement_messages, 1, timeout=1)
    assert not replacement.done() and replacement_messages[0]["status"] == 200

    disconnect.set()
    await asyncio.wait_for(disconnected.wait(), 1)
    drain.set()
    await asyncio.wait_for(asyncio.shield(task), 1)
    assert [m["type"] for m in messages] == ["http.response.start"]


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
async def test_expiry_at_start_preflight_bounds_blocked_401(monkeypatch):
    clock = Clock(datetime(2026, 1, 2, 3, tzinfo=UTC))
    expires = clock.value + timedelta(seconds=60)
    stream = _ManualStream()
    stream.context.subscription.snapshots.put_nowait(
        _snapshot_at(clock.value, b"data: {}\n\n")
    )
    send_timeout = 0.05
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"exp": expires.timestamp()},
        send_timeout_s=send_timeout,
        now=clock,
    )
    headers = adapter.raw_headers

    def expire_while_preparing_start(_response):
        # The adapter reads these headers after the last readiness check.
        clock.value = expires
        return headers

    monkeypatch.setattr(
        CameraEventStreamResponse,
        "raw_headers",
        property(expire_while_preparing_start),
        raising=False,
    )
    drain = asyncio.Event()
    watcher_stopped = asyncio.Event()
    attempted = []
    committed = []
    cancelled = False

    async def receive() -> Never:
        try:
            return await _idle_receive()
        finally:
            watcher_stopped.set()

    async def send(message):
        nonlocal cancelled
        attempted.append(message)
        if message["type"] == "http.response.start" and message["status"] == 401:
            permit = asyncio.get_running_loop().call_later(
                send_timeout + 0.1, drain.set
            )
            try:
                await drain.wait()
            except asyncio.CancelledError:
                cancelled = True
                raise
            finally:
                permit.cancel()
        committed.append(message)

    await asyncio.wait_for(adapter(SCOPE, receive, send), 2)

    assert committed == []
    (start,) = attempted
    assert start["type"] == "http.response.start"
    assert start["status"] == 401
    assert (b"www-authenticate", b"Bearer") in start["headers"]
    assert cancelled
    assert stream.context.released.is_set()
    assert watcher_stopped.is_set()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("blocked_frame", "token_ttl", "send_timeout", "drains_early"),
    [
        pytest.param("start", 0.2, 5, False, id="start"),
        pytest.param("data", 0.2, 5, False, id="data"),
        pytest.param("keepalive", 0.2, 5, False, id="keepalive"),
        pytest.param("data", 60, 0.05, False, id="send_timeout_first"),
        pytest.param("data", 0.2, 5, True, id="drains_early"),
    ],
)
async def test_pending_sse_write_stops_at_earlier_deadline(
    blocked_frame, token_ttl, send_timeout, drains_early
):
    loop = asyncio.get_running_loop()
    started_at: float | None = None
    wall_start = datetime(2026, 1, 2, 3, tzinfo=UTC)

    def now():
        if started_at is None:
            return wall_start
        return wall_start + timedelta(seconds=loop.time() - started_at)

    stream = _ManualStream()
    snapshot = _snapshot_at(wall_start, b"data: {}\n\n")
    stream.context.subscription.snapshots.put_nowait(snapshot)
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"exp": wall_start.timestamp() + token_ttl},
        keepalive_s=0.03 if blocked_frame == "keepalive" else 30,
        recheck_s=30,
        send_timeout_s=send_timeout,
        now=now,
    )
    drain = asyncio.Event()
    start_attempts = []
    messages = []
    cancelled = False

    async def send(message):
        nonlocal started_at, cancelled
        if message["type"] == "http.response.start":
            start_attempts.append(message["status"])
            block = blocked_frame == "start" and message["status"] == 200
        else:
            prefix = b"data:" if blocked_frame == "data" else b":"
            block = blocked_frame != "start" and message["body"].startswith(prefix)
        if block:
            assert started_at is None, "the held write was attempted more than once"
            started_at = loop.time()
            deadline = started_at + min(token_ttl, send_timeout)
            # Release at the next event-loop turn or after the effective deadline.
            permit = (
                loop.call_soon(drain.set)
                if drains_early
                else loop.call_at(deadline + 0.1, drain.set)
            )
            try:
                await drain.wait()
            except asyncio.CancelledError:
                cancelled = True
                raise
            finally:
                permit.cancel()
            if drains_early:
                assert loop.time() < deadline
                stream.context.subscription.closed.set()
        messages.append(message)

    await asyncio.wait_for(adapter(SCOPE, _idle_receive, send), 2)

    assert start_attempts == [200]
    if blocked_frame == "start":
        assert messages == []
    else:
        assert messages[0]["status"] == 200
        assert messages[1:-1] == (
            [{"type": "http.response.body", "body": snapshot.frame, "more_body": True}]
            if blocked_frame == "keepalive" or drains_early
            else []
        )
        assert messages[-1] == {
            "type": "http.response.body", "body": b"", "more_body": False
        }
    assert cancelled == (not drains_early)
    assert stream.context.released.is_set()
    stream.context.subscription.closed.clear()

    reopened = []

    async def send_reopened(message):
        reopened.append(message)
        if message["type"] == "http.response.body":
            stream.context.subscription.closed.set()

    stream.context.subscription.snapshots.put_nowait(snapshot)
    replacement = CameraEventStreamResponse(
        stream,
        zone_id=None,
        user_id=1,
        access_payload={"exp": wall_start.timestamp() + 60},
        now=now,
    )
    await asyncio.wait_for(replacement(SCOPE, _idle_receive, send_reopened), 2)
    assert _data(reopened) == [snapshot.frame]
    assert stream.context.released.is_set()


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
    now = datetime.now(UTC)
    first = _snapshot_at(now, b"data: first\n\n")
    subscription.closed.set()
    subscription.snapshots.put_nowait(_snapshot_at(now, b"data: pending\n\n"))

    frames = [
        frame async for frame in adapter._body(subscription, first, asyncio.Event())
    ]

    assert frames == []


@pytest.mark.anyio
@pytest.mark.parametrize("paused_at", ["start", "recheck"])
async def test_open_stream_drops_snapshot_invalidated_during_await(
    cutover, paused_at, monkeypatch
):
    before, after = cutover
    clock = Clock(before)
    stream = _ManualStream(zone_id=7)
    subscription = stream.context.subscription
    opening = _snapshot_at(before, b"data: opening\n\n")
    stale = _snapshot_at(before, b"data: stale\n\n")
    fresh = _snapshot_at(after, b"data: fresh\n\n")
    subscription.snapshots.put_nowait(stale if paused_at == "start" else opening)
    adapter = CameraEventStreamResponse(
        stream,
        zone_id=7,
        user_id=1,
        access_payload={},
        now=clock,
        recheck_s=0.02 if paused_at == "recheck" else 15,
    )
    paused = asyncio.Event()
    resume = asyncio.Event()
    messages: list[dict] = []

    async def pause():
        paused.set()
        await resume.wait()

    async def recheck():
        await pause()
        return True

    async def send(message):
        messages.append(message)
        if paused_at == "start" and message["type"] == "http.response.start":
            await pause()
        if message.get("body") == fresh.frame:
            subscription.closed.set()

    monkeypatch.setattr(adapter, "_recheck", recheck)
    task = asyncio.create_task(adapter(SCOPE, _idle_receive, send))
    try:
        await asyncio.wait_for(paused.wait(), 1)
        existing = [opening.frame] if paused_at == "recheck" else []
        assert messages[0]["status"] == 200
        assert _data(messages) == existing
        if paused_at == "recheck":
            subscription.snapshots.put_nowait(stale)
        clock.value = after
        resume.set()
        await asyncio.wait_for(stream.refreshed.wait(), 1)
        assert stream.refresh_calls == [7]
        assert _data(messages) == existing
        assert not task.done()

        subscription.snapshots.put_nowait(fresh)
        await asyncio.wait_for(task, 1)
        assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [200]
        assert _data(messages) == [*existing, fresh.frame]
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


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

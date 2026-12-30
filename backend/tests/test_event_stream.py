import asyncio
import json
import time
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from c6_helpers import Clock, committed, master_rows
from fastapi.encoders import jsonable_encoder
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.adapters.sse import CameraEventStreamResponse
from app.core.errors import AppError
from app.core.time import wib_day
from app.services import occupancy
from app.services.camera_event_stream import CHANNEL, Snapshot, Subscription
from app.services.event_stream import LIVE_CHANNEL, EventStream, LiveRead

pytestmark = pytest.mark.anyio
BASE = datetime(2026, 1, 1, 3, tzinfo=UTC)


class _Source:
    engine = validate_gate = validate_semaphore = None

    def __init__(self, subscription):
        self.subscription = subscription

    @asynccontextmanager
    async def subscribe(self, *, zone_id, user_id):
        yield self.subscription

    def refresh(self, zone_id):
        pass


async def test_bytes_queued_before_the_first_snapshot_are_skipped():
    sub = Subscription(None, 1)
    sub.snapshots = asyncio.Queue()
    sub.snapshots.put_nowait(b"data: early\n\n")
    sub.snapshots.put_nowait(Snapshot(day=wib_day(BASE), as_of=BASE, frame=b"data: first\n\n"))
    messages, done = [], asyncio.Event()

    async def receive():
        await done.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)
        if message.get("body"):
            done.set()

    response = CameraEventStreamResponse(
        _Source(sub), zone_id=None, user_id=1, access_payload={}, now=Clock(BASE)
    )
    await asyncio.wait_for(response({"type": "http"}, receive, send), 5)
    assert messages[0]["status"] == 200
    assert messages[1]["body"] == b"data: first\n\n"


FLOW = {"id": 7, "type": "people_flow"}
VIOLATION = {"id": 7, "type": "safe_zone_violation"}


def _fake(read, *, now=None):
    stream = EventStream(cast(Engine, None), media_base_url="https://cdn.example",
                         now=now or Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    stream._read_rows = read
    return stream


def _returns(items=(), cameras=None):
    return lambda key, as_of: (LiveRead({}, [], list(items), dict(cameras or {}), set()), None)


async def _notify(stream, payload="7", channel=LIVE_CHANNEL):
    stream._on_notify(channel, payload)
    await stream._run_pass()


def _drain(sub):
    items = []
    while not sub.snapshots.empty():
        items.append(sub.snapshots.get_nowait())
    return b"".join(item for item in items if isinstance(item, bytes))


async def test_every_pass_sends_occupancy_then_events():
    stream = _fake(_returns([VIOLATION]))
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        await _notify(stream)
        first, events = sub.snapshots.get_nowait(), sub.snapshots.get_nowait()
    assert b"event: occupancy.updated" in first.frame
    assert events.count(b"event: detection.created") == 1
    assert events.count(b"event: violation.created") == 1


async def test_c6_zone_payload_is_not_read_as_detection_ids():
    stream = _fake(_returns())
    async with stream.subscribe(zone_id=None, user_id=1):
        stream._on_notify(CHANNEL, "5,6")
        assert stream._pending == set()


async def test_slow_subscriber_is_closed_instead_of_losing_events():
    stream = _fake(_returns([FLOW]))
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        for _ in range(5):
            await _notify(stream)
        assert sub.closed.is_set()


async def test_oversized_batch_marker_closes_every_stream():
    stream = _fake(_returns())
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        stream._on_notify(LIVE_CHANNEL, "*")
        assert sub.closed.is_set()


async def test_ids_survive_a_pass_discarded_at_midnight():
    before = datetime(2026, 1, 1, 16, 59, 59, tzinfo=UTC)  # 23:59:59 WIB
    clock, jump = Clock(before), []

    def read(key, as_of):
        if jump:
            clock.value = jump.pop()
        return LiveRead({}, [], [FLOW], {}, set()), None

    stream = _fake(read, now=clock)
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        await stream._run_pass()
        _drain(sub)
        jump.append(before + timedelta(seconds=2))
        await _notify(stream)
        assert sub.snapshots.empty() and stream._pending == {7}
        await stream._run_pass()
        assert b"event: detection.created" in _drain(sub)
        assert stream._pending == set()


async def test_id_notified_while_a_pass_is_reading_is_sent_by_the_next_pass():
    loop, late = asyncio.get_running_loop(), ["8"]

    def read(key, as_of):
        items = [{"id": event_id, "type": "people_flow"} for event_id in stream._batch]
        if late:
            # Queued on the loop ahead of this read's own result.
            loop.call_soon_threadsafe(stream._on_notify, LIVE_CHANNEL, late.pop())
        return LiveRead({}, [], items, {}, set()), None

    stream = _fake(read)
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        await _notify(stream)
        events = _drain(sub)
        assert b'"id":7' in events and b'"id":8' not in events
        assert stream._pending == {8}
        await stream._run_pass()
        events = _drain(sub)
        assert b'"id":8' in events and b'"id":7' not in events
        assert stream._pending == set()


async def test_ids_survive_a_failed_read_and_are_sent_by_the_retry():
    fail = [True]

    def read(key, as_of):
        if fail:
            fail.pop()
            raise RuntimeError("injected query failure")
        items = [{"id": event_id, "type": "people_flow"} for event_id in stream._batch]
        return LiveRead({}, [], items, {}, set()), None

    stream = _fake(read)
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        await _notify(stream)
        assert sub.snapshots.empty() and stream._pending == {7}
        await stream._run_pass()
        assert b'"id":7' in _drain(sub)
        assert stream._pending == set()


async def test_camera_status_change_is_emitted_once():
    cameras = {3: "offline"}
    stream = _fake(lambda key, as_of: (LiveRead({}, [], [], dict(cameras), set()), None))
    async with stream.subscribe(zone_id=None, user_id=1) as sub:
        await stream._run_pass()
        _drain(sub)
        cameras[3] = "online"
        await _notify(stream, "", CHANNEL)
        events = _drain(sub)
        assert events.count(b"event: camera.status_changed") == 1
        assert b'"camera_id":3,"status":"online"' in events
        await _notify(stream, "", CHANNEL)
        assert _drain(sub) == b""


async def test_ids_are_not_kept_without_subscribers():
    stream = _fake(_returns())
    stream._on_notify(LIVE_CHANNEL, "7")
    assert stream._pending == set()
    async with stream.subscribe(zone_id=None, user_id=1):
        stream._on_notify(LIVE_CHANNEL, "7")
        assert stream._pending == {7}
    assert stream._pending == set()


async def test_ninth_stream_of_one_user_is_rejected():
    stream = _fake(_returns())
    async with AsyncExitStack() as stack:
        for _ in range(8):
            await stack.enter_async_context(stream.subscribe(zone_id=None, user_id=1))
        with pytest.raises(AppError) as error:
            await stack.enter_async_context(stream.subscribe(zone_id=None, user_id=1))
    assert error.value.status_code == 429


INSERT_VIOLATION = (
    "INSERT INTO detections (kind, detected_at, zone_id, camera_id, violation_type) "
    "VALUES ('safe_zone_violation', now(), %(zone_id)s, %(camera_id)s, 'restricted_zone')"
)


async def _next(sub):
    return await asyncio.wait_for(sub.snapshots.get(), 5)


async def test_committed_violation_arrives_within_three_seconds(engine):
    with master_rows(engine) as master:
        stream = EventStream(engine, media_base_url="https://cdn.example")
        try:
            async with stream.subscribe(zone_id=None, user_id=1) as sub:
                first = await _next(sub)
                data = json.loads(first.frame.decode().split("data: ", 1)[1].strip())
                with Session(engine) as session:
                    expected = occupancy.summary(session, period="today", start_date=None,
                                                 end_date=None, zone_id=None, as_of=first.as_of)
                assert {k: v for k, v in data.items() if k != "zones"} == jsonable_encoder(expected)

                with committed(engine) as writer:
                    writer.exec_driver_sql(INSERT_VIOLATION, master.params)
                    writer.commit()
                started = time.monotonic()
                item = await _next(sub)
                while not isinstance(item, bytes):
                    item = await _next(sub)
                assert time.monotonic() - started < 3
                assert b"event: detection.created" in item
                assert b"event: violation.created" in item
        finally:
            await stream.aclose()


async def test_listener_loss_closes_streams_and_clears_pending(engine):
    with master_rows(engine):
        stream = EventStream(engine, media_base_url="https://cdn.example")
        try:
            async with stream.subscribe(zone_id=None, user_id=1) as sub:
                await _next(sub)
                stream._pending.add(1)
                with committed(engine) as connection:
                    connection.exec_driver_sql("SELECT pg_terminate_backend(%s)", (stream.listener_pid,))
                    connection.commit()
                await asyncio.wait_for(sub.closed.wait(), 20)
                assert stream._pending == set()
        finally:
            await stream.aclose()


def _insert_flow(engine, master, detected_at) -> int:
    with committed(engine) as connection:
        new_id = connection.exec_driver_sql(
            "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
            "VALUES ('people_flow', %s, %s, %s, 'IN') RETURNING id",
            (detected_at, master.zone_id, master.camera_id),
        ).scalar_one()
        connection.commit()
    return new_id


async def test_late_night_rows_are_sent_and_future_rows_wait_until_due(engine):
    now = datetime(2026, 1, 1, 17, 5, tzinfo=UTC)  # 00:05 WIB, 2 Januari
    clock = Clock(now)
    with master_rows(engine) as master:
        stream = EventStream(engine, media_base_url="https://cdn.example", now=clock, coalesce_ms=0)
        stream._started = True
        stream._ready.set()
        try:
            async with stream.subscribe(zone_id=None, user_id=1) as sub:
                await stream._run_pass()
                _drain(sub)
                last_night, old, ahead = (
                    _insert_flow(engine, master, now + timedelta(minutes=offset))
                    for offset in (-7, -60, 2)
                )
                await _notify(stream, f"{last_night},{old},{ahead}")
                events = _drain(sub)
                assert f'"event_code":"CE-{last_night}"'.encode() in events
                assert f'"event_code":"CE-{old}"'.encode() not in events
                assert f'"event_code":"CE-{ahead}"'.encode() not in events
                assert stream._pending == {ahead}
                clock.value = now + timedelta(minutes=3)
                stream.refresh(None)
                await stream._run_pass()
                assert f'"event_code":"CE-{ahead}"'.encode() in _drain(sub)
        finally:
            await stream.aclose()


async def test_future_stamped_row_schedules_a_pass_for_when_it_counts(engine):
    with master_rows(engine) as master:
        stream = EventStream(engine, media_base_url="https://cdn.example", now=Clock(BASE))
        try:
            assert stream._read_rows(None, BASE)[1] == BASE + timedelta(seconds=20)
            _insert_flow(engine, master, BASE + timedelta(seconds=5))
            assert stream._read_rows(None, BASE)[1] == BASE + timedelta(seconds=5)
            _insert_flow(engine, master, BASE + timedelta(seconds=0.1))
            assert stream._read_rows(None, BASE)[1] == BASE + timedelta(seconds=1)
        finally:
            await stream.aclose()

"""C6 runtime: one local LISTEN session and snapshot fan-out per process."""

import asyncio
import json
import threading
import time
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from typing import Never, cast

import pytest
from c6_helpers import Clock, committed, master_rows
from c6_helpers import set_camera_online as _online
from sqlalchemy.engine import Engine

import app.services.camera_event_stream as stream_module
from app.core.errors import AppError
from app.core.time import wib_day_bounds
from app.services.camera_event_stream import CameraEventStream

pytestmark = pytest.mark.anyio

BASE = datetime(2026, 1, 1, 3, tzinfo=UTC)  # 10:00 WIB


def _insert_detection(
    engine, zone_id: int, camera_id: int, detected_at: datetime
) -> None:
    with committed(engine) as connection:
        connection.exec_driver_sql(
            "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
            "VALUES ('people_flow', %s, %s, %s, 'IN')",
            (detected_at, zone_id, camera_id),
        )
        connection.commit()


@pytest.fixture
def master(engine):
    with master_rows(engine) as rows:
        _online(engine, rows.camera_id)
        yield rows


def _payload(frame: bytes) -> dict:
    for line in frame.decode().splitlines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    raise AssertionError(f"no SSE data line in {frame!r}")


def _count(frame: bytes) -> int:
    return _payload(frame)["data"][0]["event_count"]


async def _next(sub, timeout: float = 5.0):
    return await asyncio.wait_for(sub.snapshots.get(), timeout)


async def _next_matching(sub, predicate, timeout: float = 5.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        remaining = deadline - loop.time()
        assert remaining > 0, "timed out waiting for a matching snapshot"
        snapshot = await asyncio.wait_for(sub.snapshots.get(), remaining)
        if predicate(snapshot):
            return snapshot


async def _wait_until(predicate, timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        assert loop.time() < deadline, "condition was not reached"
        await asyncio.sleep(0.01)


async def test_snapshot_frame_names_event_type(engine, master):
    stream = CameraEventStream(engine, now=Clock(BASE), coalesce_ms=0)
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            snapshot = await _next(sub)
            assert b"event: camera.event_counts.snapshot\n" in snapshot.frame
    finally:
        await stream.aclose()


async def test_commit_during_refresh_is_not_lost(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=25)
    try:
        async with AsyncExitStack() as stack:
            subscribers = [
                await stack.enter_async_context(
                    stream.subscribe(zone_id=master.zone_id, user_id=user)
                )
                for user in (1, 2)
            ]
            first = [await _next(sub) for sub in subscribers]
            assert [_count(snapshot.frame) for snapshot in first] == [0, 0]

            entered = threading.Event()
            release = threading.Event()
            armed = threading.Event()
            original = stream._read_rows

            def gated_read(zone_id, as_of):
                rows = original(zone_id, as_of)  # snapshot BEFORE the second commit
                if armed.is_set():
                    entered.set()
                    if not release.wait(10):
                        raise RuntimeError("barrier was never released")
                return rows

            stream._read_rows = gated_read
            armed.set()
            # This commit starts the gated pass and is visible in its snapshot.
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=2)
            )
            assert await asyncio.to_thread(entered.wait, 5)
            # Commit while the pass is parked after taking its snapshot.
            await asyncio.to_thread(
                _insert_detection,
                engine,
                master.zone_id,
                master.camera_id,
                BASE - timedelta(seconds=1),
            )
            release.set()

            latest = [
                await _next_matching(sub, lambda snapshot: _count(snapshot.frame) == 2)
                for sub in subscribers
            ]
            assert all(snapshot.day == BASE.date() for snapshot in latest)
    finally:
        await stream.aclose()


async def test_slow_subscriber_does_not_block_latest_snapshot(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        async with AsyncExitStack() as stack:
            fast = await stack.enter_async_context(
                stream.subscribe(zone_id=master.zone_id, user_id=1)
            )
            slow = await stack.enter_async_context(
                stream.subscribe(zone_id=master.zone_id, user_id=2)
            )
            await _next(fast)
            await _next(slow)

            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=10)
            )
            assert _count((await _next(fast)).frame) == 1
            # ``slow`` never reads between the two commits.
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=5)
            )
            assert _count((await _next(fast)).frame) == 2

            assert slow.snapshots.qsize() == 1
            pending = await _next(slow)
            assert _count(pending.frame) == 2
    finally:
        await stream.aclose()


async def test_midnight_refresh_rolls_the_wib_day_without_new_write(engine, master):
    base = datetime(2026, 1, 1, 16, 59, 57, tzinfo=UTC)  # 23:59:57 WIB
    clock = Clock(base)
    _insert_detection(
        engine, master.zone_id, master.camera_id, base - timedelta(seconds=1)
    )
    _insert_detection(
        engine, master.zone_id, master.camera_id, base + timedelta(seconds=1)
    )
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            initial = await _next(sub)
            # The full WIB day counts rows stamped ahead of the wall clock.
            assert _count(initial.frame) == 2
            assert initial.day == base.date()

            # WIB rollover clears "today" without any new write.
            clock.value = datetime(2026, 1, 1, 17, 0, 1, tzinfo=UTC)
            stream._refresh_at = clock.value - timedelta(seconds=1)
            stream._wake.set()
            rolled = await _next_matching(
                sub, lambda snapshot: snapshot.day == datetime(2026, 1, 2).date()
            )
            assert _count(rolled.frame) == 0
    finally:
        await stream.aclose()


async def test_refresh_requests_snapshot_for_new_wib_day(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            initial = await _next(sub)
            assert initial.day == BASE.date()

            clock.value = BASE + timedelta(days=1)
            stream.refresh(master.zone_id)
            rolled = await _next_matching(
                sub, lambda snapshot: snapshot.day == clock.value.date()
            )
            assert _count(rolled.frame) == 0
    finally:
        await stream.aclose()


async def test_listener_loss_closes_old_epoch_and_resubscribe_reads_db(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        async with AsyncExitStack() as stack:
            old = await stack.enter_async_context(
                stream.subscribe(zone_id=master.zone_id, user_id=1)
            )
            assert _count((await _next(old)).frame) == 0
            old_pid = stream.listener_pid
            assert old_pid is not None

            with committed(engine) as connection:
                connection.exec_driver_sql(
                    "SELECT pg_terminate_backend(%s)", (old_pid,)
                )
                connection.commit()
            await asyncio.wait_for(old.closed.wait(), 5)

            # Commit during the gap; no listener exists to receive the NOTIFY.
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
            )
            await _wait_until(lambda: stream.listener_pid not in (None, old_pid))
            with committed(engine) as connection:
                name = connection.exec_driver_sql(
                    "SELECT application_name FROM pg_stat_activity WHERE pid = %s",
                    (stream.listener_pid,),
                ).scalar_one()
            assert name.startswith("ahm-c6-listener")

            fresh = await stack.enter_async_context(
                stream.subscribe(zone_id=master.zone_id, user_id=2)
            )
            snapshot = await _next(fresh)
            assert _count(snapshot.frame) == 1
    finally:
        await stream.aclose()


async def test_snapshot_query_failure_retry_budget(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0, query_timeout_s=0.3)
    loop = asyncio.get_running_loop()
    try:
        ctx = stream.subscribe(zone_id=master.zone_id, user_id=1)
        sub = await ctx.__aenter__()
        try:
            last_good = await _next(sub)
            assert _count(last_good.frame) == 0

            original = stream._read_rows
            attempts = 0
            attempt = asyncio.Event()
            gate = threading.Semaphore(0)

            def failing_read(zone_id, as_of):
                nonlocal attempts
                attempts += 1
                loop.call_soon_threadsafe(attempt.set)
                if not gate.acquire(timeout=10):
                    raise RuntimeError("failure gate was never released")
                raise RuntimeError("injected snapshot query failure")

            stream._read_rows = failing_read
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
            )

            for _ in range(2):
                await asyncio.wait_for(attempt.wait(), 5)
                attempt.clear()
                assert not sub.closed.is_set()
                gate.release()
            await asyncio.wait_for(attempt.wait(), 5)
            attempt.clear()
            gate.release()
            await asyncio.wait_for(sub.closed.wait(), 5)

            # No failed frame is queued: the last good snapshot is untouched.
            assert sub.snapshots.empty()
            assert _count(last_good.frame) == 0

            with pytest.raises(AppError) as rejected:
                async with stream.subscribe(zone_id=master.zone_id, user_id=2):
                    pass
            assert rejected.value.status_code == 503

            stream._read_rows = original
            recovered = await _next_matching(
                sub,
                lambda snapshot: _count(snapshot.frame) == 1,
                timeout=5,
            )
            assert recovered.day == BASE.date()

            async with stream.subscribe(zone_id=master.zone_id, user_id=2) as fresh:
                assert _count((await _next(fresh)).frame) == 1
        finally:
            await ctx.__aexit__(None, None, None)
    finally:
        await stream.aclose()


async def test_run_pass_discards_frame_when_day_changes_mid_pass(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    subscription = stream_module.Subscription(master.zone_id, 1)
    stream._filters = {master.zone_id: {subscription}}
    stream._dirty.add(master.zone_id)
    entered = threading.Event()
    release = threading.Event()
    original = stream._read_rows

    def gated_read(zone_id, as_of):
        rows = original(zone_id, as_of)
        entered.set()
        if not release.wait(10):
            raise RuntimeError("day-change barrier was never released")
        return rows

    stream._read_rows = gated_read
    task = asyncio.create_task(stream._run_pass())
    try:
        await asyncio.to_thread(entered.wait, 5)
        clock.value = BASE + timedelta(days=1)
        release.set()
        await task

        assert subscription.snapshots.empty()
        assert stream._dirty == {master.zone_id}

        stream._read_rows = original
        await stream._run_pass()
        snapshot = await _next(subscription)
        assert snapshot.day == clock.value.date()
        assert _count(snapshot.frame) == 0
    finally:
        release.set()
        await stream.aclose()


async def test_refresh_target_survives_query_failure_across_midnight(engine, master):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0, query_timeout_s=10)
    subscription = stream_module.Subscription(master.zone_id, 1)
    stream._filters = {master.zone_id: {subscription}}
    stream._dirty.add(master.zone_id)
    original = stream._read_rows

    def failing_read(zone_id, as_of):
        raise RuntimeError("injected snapshot query failure")

    stream._read_rows = failing_read
    await stream._run_pass()
    refresh_at = stream._refresh_at
    assert refresh_at is not None

    clock.value = BASE + timedelta(days=1)
    stream._read_rows = original
    stream._promote_due()
    assert stream._dirty == {master.zone_id}
    await stream._run_pass()
    snapshot = await _next(subscription)
    assert snapshot.day == clock.value.date()
    assert _count(snapshot.frame) == 0
    await stream.aclose()


async def test_first_subscription_starts_listener_and_admission_fails_503(
    engine, master, monkeypatch
):
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        assert stream.listener_pid is None
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            assert stream.listener_pid is not None
            assert _count((await _next(sub)).frame) == 0
    finally:
        await stream.aclose()

    monkeypatch.setattr(stream_module, "_READY_TIMEOUT_S", 0.1)
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 1)
    broken = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:

        async def refuse():
            raise RuntimeError("listener connection refused")

        with monkeypatch.context() as patch:
            patch.setattr(broken, "_open_listener", refuse)
            with pytest.raises(AppError) as caught:
                async with broken.subscribe(zone_id=None, user_id=1):
                    pass
        assert caught.value.status_code == 503

        # A failed admission may not leak its per-user slot: with a 1/user limit
        # a leak would surface as 429, never as a retryable 503.
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 5
        while True:
            context = broken.subscribe(zone_id=None, user_id=1)
            try:
                sub = await context.__aenter__()
                break
            except AppError as exc:
                assert exc.status_code == 503, "failed admission leaked capacity"
                assert loop.time() < deadline
                await asyncio.sleep(0.02)
        try:
            await _next(sub)
        finally:
            await context.__aexit__(None, None, None)
    finally:
        await broken.aclose()


async def test_admission_capacity_limits(engine, monkeypatch):
    monkeypatch.setattr(stream_module, "MAX_STREAMS", 3)
    monkeypatch.setattr(stream_module, "MAX_STREAMS_PER_USER", 2)
    stream = CameraEventStream(engine, now=Clock(BASE), coalesce_ms=0)
    try:
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(stream.subscribe(zone_id=None, user_id=1))
            await stack.enter_async_context(stream.subscribe(zone_id=None, user_id=1))
            with pytest.raises(AppError) as per_user:
                await stack.enter_async_context(
                    stream.subscribe(zone_id=None, user_id=1)
                )
            assert per_user.value.status_code == 429

            await stack.enter_async_context(stream.subscribe(zone_id=None, user_id=2))
            with pytest.raises(AppError) as process:
                await stack.enter_async_context(
                    stream.subscribe(zone_id=None, user_id=3)
                )
            assert process.value.status_code == 503

        # Released slots are reusable and a never-started stream closes safely.
        async with stream.subscribe(zone_id=None, user_id=3) as sub:
            await _next(sub)
    finally:
        await stream.aclose()


async def test_coalesced_signals_end_in_latest_snapshot(engine, master):
    stream = CameraEventStream(engine, now=Clock(BASE), coalesce_ms=500)
    try:
        context = stream.subscribe(zone_id=master.zone_id, user_id=1)
        sub = await context.__aenter__()
        try:
            await _next(sub)
            reads = 0
            original_read = stream._read_rows

            def counted_read(zone_id, as_of):
                nonlocal reads
                reads += 1
                return original_read(zone_id, as_of)

            stream._read_rows = counted_read
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=2)
            )
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
            )
            latest = await _next_matching(
                sub, lambda snapshot: _count(snapshot.frame) == 2
            )
            assert _count(latest.frame) == 2
            assert reads == 1
        finally:
            await context.__aexit__(None, None, None)
    finally:
        await stream.aclose()


async def test_retry_at_is_not_bypassed_by_dirty_signals():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    try:
        stream._filters[None] = {stream_module.Subscription(None, 1)}
        stream._retry_at = time.monotonic() + 10
        stream._mark_dirty({None})
        timeout = stream._next_timeout()
        assert timeout is not None and timeout > 9
    finally:
        await stream.aclose()


async def test_new_subscriber_does_not_get_inflight_pass_frame():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    stream._query_healthy = True
    ctx1 = stream.subscribe(zone_id=None, user_id=1)
    await ctx1.__aenter__()
    entered = threading.Event()
    release = threading.Event()

    def slow_read(zone_id, as_of):
        entered.set()
        assert release.wait(10)
        return []

    stream._read_rows = slow_read
    pass_task = asyncio.create_task(stream._run_pass())
    assert await asyncio.to_thread(entered.wait, 5)

    ctx2 = stream.subscribe(zone_id=None, user_id=2)
    sub2 = await ctx2.__aenter__()
    release.set()
    await pass_task

    assert sub2.snapshots.empty()
    stream._read_rows = lambda zone_id, as_of: []
    await stream._run_pass()
    snapshot = await asyncio.wait_for(sub2.snapshots.get(), 1)
    assert snapshot.day == BASE.date()

    await ctx2.__aexit__(None, None, None)
    await ctx1.__aexit__(None, None, None)
    await stream.aclose()


async def test_partial_filter_failure_keeps_other_zone_open():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    stream._query_healthy = True
    ctx1 = stream.subscribe(zone_id=1, user_id=1)
    sub1 = await ctx1.__aenter__()
    ctx2 = stream.subscribe(zone_id=2, user_id=2)
    sub2 = await ctx2.__aenter__()

    def read(zone_id, as_of):
        if zone_id == 2:
            raise RuntimeError("zone 2 query failed")
        return []

    stream._read_rows = read
    for _ in range(3):
        stream._mark_dirty({1, 2}, immediate=True)
        await stream._run_pass()

    assert not sub1.closed.is_set()
    assert sub2.closed.is_set()
    assert stream._query_healthy is True

    await ctx2.__aexit__(None, None, None)
    await ctx1.__aexit__(None, None, None)
    await stream.aclose()


async def test_refresh_loop_survives_unexpected_pass_exception():
    stream = CameraEventStream(
        cast(Engine, None), now=Clock(BASE), query_timeout_s=0.01
    )
    stream._filters[None] = {stream_module.Subscription(None, 1)}

    async def boom():
        raise RuntimeError("unexpected pass failure")

    stream._run_pass = boom
    stream._mark_dirty({None}, immediate=True)
    task = asyncio.create_task(stream._refresh_loop())
    loop = asyncio.get_running_loop()
    try:
        deadline = loop.time() + 1
        while stream._failures == 0 and loop.time() < deadline:
            await asyncio.sleep(0.01)
        assert stream._failures >= 1
        assert not task.done()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await stream.aclose()


async def test_refresh_deadline_uses_wib_midnight():
    # 23:59:59 WIB; the next pass is scheduled at the day boundary.
    base = datetime(2026, 1, 1, 16, 59, 59, tzinfo=UTC)
    stream = CameraEventStream(cast(Engine, None), now=Clock(base))
    try:
        stream._filters[None] = {stream_module.Subscription(None, 1)}
        stream._dirty.add(None)
        stream._read_rows = lambda zone_id, as_of: []
        await stream._run_pass()
        timeout = stream._next_timeout()
        assert timeout is not None and 0 < timeout <= 2
    finally:
        await stream.aclose()


async def test_refresh_deadline_is_wib_midnight_only():
    # 10:00 WIB: only the WIB-day boundary may schedule the next pass.
    base = datetime(2026, 1, 1, 3, tzinfo=UTC)
    stream = CameraEventStream(cast(Engine, None), now=Clock(base))
    try:
        stream._filters[None] = {stream_module.Subscription(None, 1)}
        stream._dirty.add(None)
        stream._read_rows = lambda zone_id, as_of: []
        await stream._run_pass()
        refresh_at = stream._refresh_at
        assert refresh_at is not None
        assert refresh_at == wib_day_bounds(base.date())[1]
        assert (refresh_at - base).total_seconds() == 14 * 60 * 60
        timeout = stream._next_timeout()
        assert timeout is not None and timeout <= 60
    finally:
        await stream.aclose()


async def test_promote_due_does_no_database_work_before_boundary():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE))
    try:
        stream._filters[None] = {stream_module.Subscription(None, 1)}
        stream._refresh_at = wib_day_bounds(BASE.date())[1]

        def fail_read(zone_id, as_of):
            raise AssertionError("read_rows must not run before the boundary")

        stream._read_rows = fail_read
        stream._promote_due()
        assert stream._dirty == set()

        refresh_at = stream._refresh_at
        assert refresh_at is not None
        stream._now = Clock(refresh_at + timedelta(seconds=1))
        stream._promote_due()
        assert stream._dirty == {None}
    finally:
        await stream.aclose()


async def test_idle_reset_clears_refresh_target():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE))
    stream._refresh_at = wib_day_bounds(BASE.date())[1]
    stream._reset_idle_failure_episode()
    assert stream._refresh_at is None
    assert stream._next_timeout() is None
    await stream.aclose()


async def test_db_gate_slot_timeout_does_not_leak_semaphore():
    gate = stream_module._DbGate(1)
    with gate.slot(), pytest.raises(TimeoutError), gate.slot(timeout=0.01):
        pass
    with gate.slot(timeout=0.01):
        pass


async def test_notification_payload_parsing_and_broadcast_coalesce():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=50)
    try:
        stream._filters = {
            1: {stream_module.Subscription(1, 1)},
            2: {stream_module.Subscription(2, 1)},
            None: {stream_module.Subscription(None, 1)},
        }
        assert stream._notification_keys("") == {1, 2, None}
        assert stream._notification_keys("1,2") == {1, 2, None}
        assert stream._notification_keys("bad") == {1, 2, None}

        stream._mark_dirty({None}, coalesce_s=0.25)
        timeout = stream._next_timeout()
        assert timeout is not None and 0.2 < timeout <= 0.3
    finally:
        await stream.aclose()


async def test_release_resets_stale_failure_counters(engine, master):
    stream = CameraEventStream(engine, now=Clock(BASE), coalesce_ms=0)
    try:
        context = stream.subscribe(zone_id=master.zone_id, user_id=1)
        subscription = await context.__aenter__()
        original_read = stream._read_rows
        original_timeout = stream._query_timeout_s
        try:
            await _next(subscription)
            stream._query_timeout_s = 0.01

            def failing_read(zone_id, as_of):
                raise RuntimeError("injected snapshot query failure")

            stream._read_rows = failing_read
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
            )
            await asyncio.wait_for(subscription.closed.wait(), 5)
        finally:
            stream._query_timeout_s = original_timeout
            stream._read_rows = original_read
            await context.__aexit__(None, None, None)

        async with stream.subscribe(zone_id=master.zone_id, user_id=2) as fresh:
            snapshot = await _next(fresh)
            assert _count(snapshot.frame) == 1
    finally:
        await stream.aclose()


async def test_aclose_before_subscribe_is_idempotent(engine):
    stream = CameraEventStream(engine, now=Clock(BASE))
    await stream.aclose()
    await stream.aclose()
    assert stream.listener_pid is None
    with pytest.raises(AppError) as caught:
        async with stream.subscribe(zone_id=None, user_id=1):
            pass
    assert caught.value.status_code == 503


async def test_aclose_wakes_first_admission(engine):
    stream = CameraEventStream(engine, now=Clock(BASE))
    entered = asyncio.Event()

    async def parked() -> Never:
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError("parked listener unexpectedly woke")

    stream._open_listener = parked
    context = stream.subscribe(zone_id=None, user_id=1)
    admission = asyncio.create_task(context.__aenter__())
    try:
        await asyncio.wait_for(entered.wait(), 5)
        await asyncio.wait_for(stream.aclose(), 2)
        with pytest.raises(AppError) as caught:
            await asyncio.wait_for(admission, 1)
        assert caught.value.status_code == 503
    finally:
        admission.cancel()
        await asyncio.gather(admission, return_exceptions=True)
        await stream.aclose()

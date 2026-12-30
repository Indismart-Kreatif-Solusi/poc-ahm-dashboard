"""C6 runtime: one local LISTEN session and snapshot fan-out per process."""

import asyncio
import json
import threading
import time
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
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


@pytest.fixture
def advance_retry_clock(monkeypatch):
    monotonic = 0.0
    monkeypatch.setattr(
        stream_module, "time", SimpleNamespace(monotonic=lambda: monotonic)
    )

    def advance():
        nonlocal monotonic
        monotonic += 10

    return advance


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


async def test_snapshot_cutoff_is_the_query_time_not_the_publication_time():
    clock = Clock(BASE)
    stream = CameraEventStream(cast(Engine, None), now=clock, coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    later = BASE + timedelta(seconds=5)

    def read(zone_id, as_of):
        assert as_of == BASE
        clock.value = later  # Advance during I/O, before the pass publishes.
        return [], None

    stream._read_rows = read
    try:
        async with stream.subscribe(zone_id=1, user_id=1) as sub:
            await stream._run_pass()
            snapshot = await _next(sub, timeout=1)
            assert clock.value == later
            assert snapshot.as_of == BASE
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


async def test_pending_detection_refreshes_the_recorded_zone_without_new_write(
    engine, master
):
    new_zone = master.add_zone()
    due = BASE + timedelta(seconds=1)
    with committed(engine) as connection:
        connection.exec_driver_sql(
            "UPDATE cameras SET zone_id = %s, is_online = false WHERE id = %s",
            (new_zone, master.camera_id),
        )
        connection.commit()
    _insert_detection(engine, master.zone_id, master.camera_id, due)

    # Anchor a ticking simulated WIB day after the fixture commits: only the
    # real refresh loop can publish when the already-stored detection is due.
    started = time.monotonic()
    stream = CameraEventStream(
        engine,
        now=lambda: BASE + timedelta(seconds=time.monotonic() - started),
        coalesce_ms=0,
    )
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            assert _payload((await _next(sub)).frame)["data"] == []
            try:
                arrival = await _next(sub, timeout=3)
            except TimeoutError:
                pytest.fail("the pending detection did not trigger a snapshot")
            [row] = _payload(arrival.frame)["data"]
            assert row["camera"]["id"] == master.camera_id
            assert row["camera"]["status"] == "offline"
            assert row["zone"]["id"] == master.zone_id
            assert row["event_count"] == 1
    finally:
        await stream.aclose()


async def test_midnight_refresh_rolls_the_wib_day_without_new_write(engine, master):
    base = datetime(2026, 1, 1, 16, 59, 59, tzinfo=UTC)  # 23:59:59 WIB
    _insert_detection(
        engine, master.zone_id, master.camera_id, base - timedelta(seconds=1)
    )
    started = time.monotonic()
    stream = CameraEventStream(
        engine,
        now=lambda: base + timedelta(seconds=time.monotonic() - started),
        coalesce_ms=0,
    )
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            initial = await _next(sub)
            assert _count(initial.frame) == 1
            assert initial.day == base.date()

            rolled = await _next_matching(
                sub, lambda snapshot: snapshot.day == datetime(2026, 1, 2).date()
            )
            assert _count(rolled.frame) == 0
    finally:
        await stream.aclose()


async def test_clock_rewind_refreshes_same_wib_day_without_new_write(engine, master):
    detected_at = BASE - timedelta(seconds=1)
    _insert_detection(engine, master.zone_id, master.camera_id, detected_at)
    clock = Clock(BASE)
    stream = CameraEventStream(engine, now=clock, coalesce_ms=0)
    try:
        async with stream.subscribe(zone_id=master.zone_id, user_id=1) as sub:
            initial = await _next(sub)
            assert _count(initial.frame) == 1

            clock.value = detected_at
            stream._wake.set()  # Simulate the idle recheck without dirtying the filter.
            try:
                rewound = await _next(sub, timeout=2)
            except TimeoutError:
                pytest.fail("the idle clock recheck did not refresh the rewound snapshot")
            assert rewound.day == initial.day
            assert _count(rewound.frame) == 0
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
            attempt = asyncio.Event()
            gate = threading.Semaphore(0)

            def failing_read(zone_id, as_of):
                loop.call_soon_threadsafe(attempt.set)
                if not gate.acquire(timeout=10):
                    raise RuntimeError("failure gate was never released")
                raise RuntimeError("injected snapshot query failure")

            stream._read_rows = failing_read
            _insert_detection(
                engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
            )

            for _ in range(3):
                await asyncio.wait_for(attempt.wait(), 5)
                attempt.clear()
                assert not sub.closed.is_set()
                gate.release()
            await asyncio.wait_for(sub.closed.wait(), 5)

            # No failed frame is queued: the last good snapshot is untouched.
            assert sub.snapshots.empty()
            assert _count(last_good.frame) == 0

            with pytest.raises(AppError) as rejected:
                async with stream.subscribe(zone_id=master.zone_id, user_id=2):
                    pass
            assert rejected.value.status_code == 503
        finally:
            await ctx.__aexit__(None, None, None)
        stream._read_rows = original
        async with stream.subscribe(zone_id=master.zone_id, user_id=2) as fresh:
            recovered = await _next(fresh)
            assert _count(recovered.frame) == 1
            assert recovered.day == BASE.date()
            assert sub.snapshots.empty()
    finally:
        await stream.aclose()


@pytest.mark.parametrize(
    "clock_delta", [timedelta(days=1), -timedelta(seconds=1)], ids=["next-day", "rewind"]
)
async def test_run_pass_discards_frame_when_clock_invalidates_it_mid_pass(
    engine, master, clock_delta
):
    _insert_detection(
        engine, master.zone_id, master.camera_id, BASE - timedelta(seconds=1)
    )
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
            raise RuntimeError("clock-change barrier was never released")
        return rows

    stream._read_rows = gated_read
    task = asyncio.create_task(stream._run_pass())
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        clock.value = BASE + clock_delta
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
    assert stream._refresh_windows[master.zone_id][1] == wib_day_bounds(BASE.date())[1]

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
        return [], None

    stream._read_rows = slow_read
    pass_task = asyncio.create_task(stream._run_pass())
    assert await asyncio.to_thread(entered.wait, 5)

    ctx2 = stream.subscribe(zone_id=None, user_id=2)
    sub2 = await ctx2.__aenter__()
    release.set()
    await pass_task

    assert sub2.snapshots.empty()
    stream._read_rows = lambda zone_id, as_of: ([], None)
    await stream._run_pass()
    snapshot = await asyncio.wait_for(sub2.snapshots.get(), 1)
    assert snapshot.day == BASE.date()

    await ctx2.__aexit__(None, None, None)
    await ctx1.__aexit__(None, None, None)
    await stream.aclose()


async def test_reopened_filter_does_not_inherit_inflight_snapshot_or_deadline():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    entered = threading.Event()
    release = threading.Event()

    def slow_read(zone_id, as_of):
        entered.set()
        assert release.wait(5)
        return [], None

    stream._read_rows = slow_read
    task = None
    try:
        async with stream.subscribe(zone_id=1, user_id=1) as original:
            task = asyncio.create_task(stream._run_pass())
            assert await asyncio.to_thread(entered.wait, 2)
        async with stream.subscribe(zone_id=1, user_id=2) as reopened:
            release.set()
            await task
            assert original.snapshots.empty()
            assert reopened.snapshots.empty()
            assert 1 not in stream._refresh_windows
            stream._read_rows = lambda zone_id, as_of: ([], None)
            await stream._run_pass()
            await _next(reopened)
    finally:
        release.set()
        if task is not None and not task.done():
            await task
        await stream.aclose()


@pytest.mark.parametrize(
    "recover_while_registered",
    [False, True],
    ids=["release-before-retry", "recover-while-registered"],
)
async def test_scoped_query_failures_do_not_close_untouched_filter(
    engine, master, advance_retry_clock, recover_while_registered
):
    zone_a = master.add_zone()
    zone_b = master.zone_id
    stream = CameraEventStream(engine, now=Clock(BASE), coalesce_ms=0)
    # Drive the real refresh passes directly, without background scheduling.
    stream._started = True
    stream._ready.set()
    original_read = stream._read_rows
    attempts = []
    fail_a = True

    def read(zone_id, as_of):
        attempts.append(zone_id)
        if zone_id == zone_a and fail_a:
            raise RuntimeError("injected zone A query failure")
        return original_read(zone_id, as_of)

    try:
        async with stream.subscribe(zone_id=zone_b, user_id=2) as sub_b:
            async with stream.subscribe(zone_id=zone_a, user_id=1) as sub_a:
                await stream._run_pass()
                assert _payload((await _next(sub_a)).frame)["data"] == []
                assert _count((await _next(sub_b)).frame) == 0

                stream._read_rows = read
                stream.refresh(zone_a)
                for attempt in range(1, 4):
                    await stream._run_pass()
                    assert attempts == [zone_a] * attempt
                    assert sub_a.closed.is_set() == (attempt == 3)
                    if attempt < 3:
                        advance_retry_clock()
                        stream._promote_due()

                assert not sub_b.closed.is_set()
                assert sub_b.snapshots.empty()
                with pytest.raises(AppError) as rejected:
                    async with stream.subscribe(zone_id=zone_a, user_id=3):
                        pytest.fail("admitted a subscriber to the failed filter")
                assert rejected.value.status_code == 503

                if recover_while_registered:
                    # A can recover without a NOTIFY while its closed context exists.
                    fail_a = False
                    advance_retry_clock()
                    stream._promote_due()
                    await stream._run_pass()
                    assert attempts == [zone_a] * 4
                    async with stream.subscribe(zone_id=zone_a, user_id=3) as fresh:
                        await stream._run_pass()
                        assert _payload((await _next(fresh)).frame)["data"] == []
                    assert attempts == [zone_a] * 5
                    assert sub_a.closed.is_set()
                    assert sub_a.snapshots.empty()

            attempts_at_release = len(attempts)

            # The remaining retry deadline cannot poll B once A has released.
            advance_retry_clock()
            stream._promote_due()
            await stream._run_pass()
            assert len(attempts) == attempts_at_release
            assert not sub_b.closed.is_set()
            assert sub_b.snapshots.empty()

            _insert_detection(
                engine, zone_b, master.camera_id, BASE - timedelta(seconds=1)
            )
            stream.refresh(zone_b)
            async with stream.subscribe(zone_id=zone_b, user_id=4) as fresh:
                await stream._run_pass()
                assert _count((await _next(sub_b)).frame) == 1
                assert _count((await _next(fresh)).frame) == 1
    finally:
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
        return [], None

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


async def test_all_selected_query_failures_close_zone_and_fleet(advance_retry_clock):
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()

    def read(zone_id, as_of):
        if zone_id in (None, 1):
            raise RuntimeError("injected query failure")
        return [], None

    stream._read_rows = read
    try:
        async with (
            stream.subscribe(zone_id=None, user_id=1) as fleet,
            stream.subscribe(zone_id=1, user_id=2) as zone,
        ):
            for attempt in range(1, 4):
                await stream._run_pass()
                for sub in (fleet, zone):
                    assert sub.closed.is_set() == (attempt == 3)
                    assert sub.snapshots.empty()
                advance_retry_clock()
                stream._promote_due()
            for key in (None, 1):
                with pytest.raises(AppError) as rejected:
                    async with stream.subscribe(zone_id=key, user_id=3):
                        pytest.fail("admitted a subscriber to a failed filter")
                assert rejected.value.status_code == 503
            async with stream.subscribe(zone_id=2, user_id=3) as healthy:
                await stream._run_pass()
                assert _payload((await _next(healthy)).frame)["data"] == []
    finally:
        await stream.aclose()


async def test_inflight_third_query_failure_preserves_late_same_filter_subscriber(
    advance_retry_clock,
):
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE), coalesce_ms=0)
    stream._started = True
    stream._ready.set()
    loop = asyncio.get_running_loop()
    third_read = asyncio.Event()
    release = threading.Event()
    attempts = 0

    def read(zone_id, as_of):
        nonlocal attempts
        attempts += 1
        if attempts == 3:
            loop.call_soon_threadsafe(third_read.set)
            assert release.wait(5)
        raise RuntimeError("injected query failure")

    stream._read_rows = read
    task = None
    try:
        async with AsyncExitStack() as stack:
            old = await stack.enter_async_context(stream.subscribe(zone_id=1, user_id=1))
            for _ in range(2):
                await stream._run_pass()
                advance_retry_clock()
                stream._promote_due()
            task = asyncio.create_task(stream._run_pass())
            await asyncio.wait_for(third_read.wait(), 5)
            late = await stack.enter_async_context(stream.subscribe(zone_id=1, user_id=2))
            release.set()
            await task

            assert old.closed.is_set()
            assert not late.closed.is_set()
            assert late.snapshots.empty()

            stream._read_rows = lambda zone_id, as_of: ([], None)
            advance_retry_clock()
            stream._promote_due()
            await stream._run_pass()
            assert _payload((await _next(late)).frame)["data"] == []
            assert old.snapshots.empty()
    finally:
        release.set()
        if task is not None and not task.done():
            await task
        await stream.aclose()


async def test_repeated_snapshot_encoding_failure_exhausts_shared_budget(monkeypatch):
    stream = CameraEventStream(
        cast(Engine, None), now=Clock(BASE), coalesce_ms=0, query_timeout_s=0
    )
    stream._started = True
    stream._ready.set()
    fail_read = False
    fail_encode = True
    encode_attempts = 0
    permit = asyncio.Semaphore(0)
    completed = asyncio.Queue()
    run_pass = stream._run_pass
    encode = stream_module.format_sse_event

    def read(zone_id, as_of):
        if fail_read:
            raise RuntimeError("injected query failure")
        return [], None

    def encode_snapshot(**kwargs):
        nonlocal encode_attempts
        encode_attempts += 1
        if fail_encode:
            raise RuntimeError("injected snapshot encoding failure")
        return encode(**kwargs)

    async def controlled_pass():
        await permit.acquire()
        try:
            await run_pass()
        finally:
            # The loop handles any exception before next yielding control.
            completed.put_nowait(None)

    async def next_pass():
        permit.release()
        await asyncio.wait_for(completed.get(), 5)

    async def assert_admission_unavailable():
        with pytest.raises(AppError) as rejected:
            async with stream.subscribe(zone_id=1, user_id=2):
                pytest.fail("admitted a subscriber before the refresh loop recovered")
        assert rejected.value.status_code == 503

    stream._read_rows = read
    monkeypatch.setattr(stream, "_run_pass", controlled_pass)
    monkeypatch.setattr(stream_module, "format_sse_event", encode_snapshot)
    try:
        async with stream.subscribe(zone_id=1, user_id=1) as sub:
            task = asyncio.create_task(stream._refresh_loop())
            try:
                # No new dirty signals: the loop must schedule each retry itself.
                for attempt in range(1, 4):
                    await next_pass()
                    assert encode_attempts == attempt
                    assert sub.closed.is_set() == (attempt == 3)
                await assert_admission_unavailable()

                # With only closed subscribers left, a retry must still encode.
                await next_pass()
                assert encode_attempts == 4
                await assert_admission_unavailable()

                fail_read = True
                await next_pass()
                assert encode_attempts == 4
                await assert_admission_unavailable()

                fail_read = False
                fail_encode = False
                await next_pass()
                assert encode_attempts == 5
                async with stream.subscribe(zone_id=1, user_id=2) as fresh:
                    await next_pass()
                    assert _payload((await _next(fresh)).frame)["data"] == []
                assert sub.closed.is_set()
                assert sub.snapshots.empty()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    finally:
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
        stream._read_rows = lambda zone_id, as_of: ([], None)
        await stream._run_pass()
        timeout = stream._next_timeout()
        assert timeout is not None and 0 < timeout <= 2
    finally:
        await stream.aclose()


async def test_refresh_deadline_without_pending_detections_is_wib_midnight():
    # 10:00 WIB: a distant wall-clock recheck does not imply a DB pass.
    base = datetime(2026, 1, 1, 3, tzinfo=UTC)
    stream = CameraEventStream(cast(Engine, None), now=Clock(base))
    try:
        stream._filters[None] = {stream_module.Subscription(None, 1)}
        stream._dirty.add(None)
        stream._read_rows = lambda zone_id, as_of: ([], None)
        await stream._run_pass()
        _, refresh_at = stream._refresh_windows[None]
        assert refresh_at == wib_day_bounds(base.date())[1]
        assert (refresh_at - base).total_seconds() == 14 * 60 * 60
        timeout = stream._next_timeout()
        assert timeout is not None and timeout <= 60
    finally:
        await stream.aclose()


async def test_promote_due_marks_only_filters_outside_their_refresh_window():
    clock = Clock(BASE)
    stream = CameraEventStream(cast(Engine, None), now=clock)
    try:
        stream._filters = {
            zone_id: {stream_module.Subscription(zone_id, 1)} for zone_id in (1, 2)
        }
        deadline = BASE + timedelta(microseconds=1)
        stream._refresh_windows = {
            1: (BASE, deadline),
            2: (BASE - timedelta(seconds=1), wib_day_bounds(BASE.date())[1]),
        }

        stream._promote_due()
        assert stream._dirty == set()

        clock.value = deadline
        stream._promote_due()
        assert stream._dirty == {1}
    finally:
        await stream.aclose()


async def test_idle_reset_clears_refresh_windows():
    stream = CameraEventStream(cast(Engine, None), now=Clock(BASE))
    stream._refresh_windows[None] = (BASE, wib_day_bounds(BASE.date())[1])
    stream._reset_idle_failure_episode()
    assert not stream._refresh_windows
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

"""Process-local LISTEN fan-out for camera event counts.

One supervisor per process owns a dedicated psycopg ``LISTEN`` connection and
one refresh task. Subscribers never touch the listener; they read the newest
encoded frame from a latest-only slot. Both tasks start with the first
``subscribe`` and stop with ``aclose``.

The module also holds the shared ``NotifyStream`` base; the latest-only slot is
the C6 behaviour, since each subclass sets its own queue size.
"""

import asyncio
import contextlib
import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import uuid4

import psycopg
from fastapi.sse import format_sse_event
from psycopg import sql
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.envelope import ok
from app.core.errors import AppError
from app.core.time import now_utc, wib_day, wib_day_bounds
from app.models import Detection
from app.services import master
from app.services.camera_events import camera_event_counts

logger = logging.getLogger(__name__)

CHANNEL = "c6_event_counts_changed"
MAX_STREAMS = 32
MAX_STREAMS_PER_USER = 4
_READY_TIMEOUT_S = 5.0
_NOTIFY_TIMEOUT_S = 15.0
_PROBE_TIMEOUT_S = 5.0
_CONNECT_TIMEOUT_S = 5.0
_BACKOFF_MIN_S = 0.25
_BACKOFF_MAX_S = 5.0
_FAILURE_BUDGET = 3
_BROADCAST_COALESCE_S = 0.25
# Snapshot reads and session checks use separate gates, each with this limit.
# The pool timeout bounds connection waits when these and other requests overlap.
_MAX_CONCURRENT_READS = 4


def unavailable(message: str = "Stream peristiwa belum tersedia") -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", message)


def _too_many() -> AppError:
    return AppError(
        429, "TOO_MANY_REQUESTS", "Terlalu banyak stream untuk pengguna ini"
    )


class _DbGate:
    """Bound actual worker threads, not just cancelled event-loop awaits."""

    def __init__(self, limit: int) -> None:
        self._semaphore = threading.BoundedSemaphore(limit)

    @contextlib.contextmanager
    def slot(self, timeout: float | None = None):
        acquired = self._semaphore.acquire(timeout=timeout)
        if not acquired:
            raise TimeoutError("DB gate wait timed out")
        try:
            yield
        finally:
            self._semaphore.release()


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One encoded frame and the WIB day and cutoff used by its query."""

    day: date
    as_of: datetime
    frame: bytes


@dataclass(frozen=True, slots=True)
class _InvalidZone:
    message: str


class Subscription:
    """A single stream consumer with a bounded pending queue."""

    def __init__(self, zone_id: int | None, user_id: int, maxsize: int = 1) -> None:
        self.zone_id = zone_id
        self.user_id = user_id
        # Items are Snapshot | bytes; Any spares single-type consumers a narrowing.
        self.snapshots: asyncio.Queue[Any] = asyncio.Queue(maxsize)
        self.zone_not_found: str | None = None
        self.closed = asyncio.Event()


def _encode_snapshot_frame(rows: list[dict]) -> bytes:
    return format_sse_event(
        event="camera.event_counts.snapshot",
        data_str=json.dumps(ok(rows), separators=(",", ":"), ensure_ascii=False),
    )


def _offer(subscription: Subscription, snapshot: Snapshot) -> None:
    try:
        subscription.snapshots.put_nowait(snapshot)
    except asyncio.QueueFull:
        with contextlib.suppress(asyncio.QueueEmpty):
            subscription.snapshots.get_nowait()
        subscription.snapshots.put_nowait(snapshot)


class _SubscriptionContext:
    def __init__(self, stream: "NotifyStream", zone_id: int | None, user_id: int):
        self._stream = stream
        self._zone_id = zone_id
        self._user_id = user_id
        self._subscription: Subscription | None = None

    async def __aenter__(self) -> Subscription:
        self._subscription = await self._stream._admit(self._zone_id, self._user_id)
        return self._subscription

    async def __aexit__(self, *exc_info) -> bool:
        if self._subscription is not None:
            self._stream._release(self._subscription)
            self._subscription = None
        return False


class NotifyStream:
    """Process-wide LISTEN session and local snapshot fan-out."""

    channels: tuple[str, ...] = (CHANNEL,)
    application_name: str = "ahm-c6-listener"
    queue_size: int = 1

    def __init__(
        self,
        engine: Engine,
        *,
        now: Callable[[], datetime] = now_utc,
        coalesce_ms: int = 50,
        query_timeout_s: float = 2,
    ) -> None:
        self._engine = engine
        self._now = now
        self._coalesce_s = max(0, coalesce_ms) / 1000
        self._query_timeout_s = float(query_timeout_s)

        self._read_gate = _DbGate(_MAX_CONCURRENT_READS)
        self._validate_gate = _DbGate(_MAX_CONCURRENT_READS)
        self._validate_semaphore = asyncio.Semaphore(_MAX_CONCURRENT_READS)

        self.listener_pid: int | None = None

        self._filters: dict[int | None, set[Subscription]] = {}
        self._dirty: set[int | None] = set()
        self._retry_keys: set[int | None] = set()
        self._coalesce_from: float | None = None
        self._wake = asyncio.Event()
        self._state = asyncio.Event()
        self._ready = asyncio.Event()

        self._total = 0
        self._per_user: dict[int, int] = {}

        self._listener_task: asyncio.Task | None = None
        self._refresh_task: asyncio.Task | None = None
        self._listener_conn: psycopg.AsyncConnection | None = None
        self._listener_was_ready = False
        self._failed = False
        self._started = False
        self._closed = False

        # Counts listener connection attempts and losses, not one-per-epoch;
        # a disconnect/reconnect cycle bumps this twice.
        self._generation = 0
        self._failures = 0
        self._key_failures: dict[int | None, int] = {}
        self._query_healthy = True
        # Valid wall-clock interval [as_of, next_due) for each live filter.
        self._refresh_windows: dict[int | None, tuple[datetime, datetime]] = {}
        self._retry_at: float | None = None

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def validate_gate(self) -> _DbGate:
        return self._validate_gate

    @property
    def validate_semaphore(self) -> asyncio.Semaphore:
        return self._validate_semaphore

    def subscribe(
        self, *, zone_id: int | None, user_id: int
    ) -> contextlib.AbstractAsyncContextManager[Subscription]:
        return _SubscriptionContext(self, zone_id, user_id)

    def refresh(self, zone_id: int | None) -> None:
        """Ask for a fresh pass after an invalid snapshot was dropped."""
        if zone_id in self._filters:
            self._mark_dirty({zone_id}, immediate=True)

    def _limits(self) -> tuple[int, int]:
        """Stream capacity per process and per user."""
        return MAX_STREAMS, MAX_STREAMS_PER_USER

    async def _admit(self, zone_id: int | None, user_id: int) -> Subscription:
        if self._closed or self._failed:
            raise unavailable()
        if not self._filters:
            self._reset_idle_failure_episode()
        max_streams, max_per_user = self._limits()
        if self._total >= max_streams:
            raise unavailable("Kapasitas stream proses penuh")
        if self._per_user.get(user_id, 0) >= max_per_user:
            raise _too_many()
        if (
            not self._query_healthy
            or self._key_failures.get(zone_id, 0) >= _FAILURE_BUDGET
        ):
            raise unavailable("Snapshot peristiwa sedang tidak tersedia")

        self._total += 1
        self._per_user[user_id] = self._per_user.get(user_id, 0) + 1
        subscription = Subscription(zone_id, user_id, self.queue_size)
        try:
            await self._ensure_ready()
            if (
                self._closed
                or self._failed
                or not self._query_healthy
                or self._key_failures.get(zone_id, 0) >= _FAILURE_BUDGET
            ):
                raise unavailable()
            self._filters.setdefault(zone_id, set()).add(subscription)
            self._mark_dirty({zone_id}, immediate=True)
        except BaseException:
            self._release_capacity(user_id)
            raise
        return subscription

    def _release_capacity(self, user_id: int) -> None:
        self._total = max(0, self._total - 1)
        remaining = self._per_user.get(user_id, 0) - 1
        if remaining > 0:
            self._per_user[user_id] = remaining
        else:
            self._per_user.pop(user_id, None)

    def _reset_idle_failure_episode(self) -> None:
        # No audience: don't carry a stale failure streak into the next one, and
        # let a new subscriber probe a possibly recovered DB. Without this, the
        # empty stream has no pass left to heal its own 503.
        self._dirty.clear()
        self._retry_keys.clear()
        self._key_failures.clear()
        self._failures = 0
        self._query_healthy = True
        self._retry_at = None
        self._refresh_windows.clear()

    def _release(self, subscription: Subscription) -> None:
        self._release_capacity(subscription.user_id)
        zone_id = subscription.zone_id
        subscribers = self._filters.get(zone_id)
        if subscribers is None or subscription not in subscribers:
            # A terminally invalidated group was detached. Its exit still owns
            # capacity, but must not touch a new group using the same zone id.
            return
        subscribers.remove(subscription)
        if not subscribers:
            self._remove_filter(zone_id)
            if not self._filters:
                self._reset_idle_failure_episode()
            self._wake.set()

    def _remove_filter(self, zone_id: int | None) -> None:
        del self._filters[zone_id]
        self._dirty.discard(zone_id)
        self._retry_keys.discard(zone_id)
        self._key_failures.pop(zone_id, None)
        self._refresh_windows.pop(zone_id, None)
        if not self._dirty:
            self._coalesce_from = None

    def _invalidate_filter(
        self, zone_id: int | None, audience: set[Subscription], message: str
    ) -> None:
        group = self._filters[zone_id]
        self._remove_filter(zone_id)
        for subscription in audience:
            if subscription not in group:
                continue
            group.remove(subscription)
            if not subscription.closed.is_set():
                subscription.zone_not_found = message
                if not subscription.snapshots.empty():
                    subscription.snapshots.get_nowait()
                subscription.closed.set()
        if group:
            # Admissions during the read need a fresh snapshot; the zone may
            # have reactivated by the time their first query runs.
            self._filters[zone_id] = group.copy()
            self._mark_dirty({zone_id}, immediate=True)

    async def _ensure_ready(self) -> None:
        if self._closed or self._failed:
            raise unavailable()
        if not self._started:
            self._started = True
            self._listener_task = asyncio.create_task(self._listen_loop())
            self._refresh_task = asyncio.create_task(self._refresh_loop())
        if self._ready.is_set():
            return
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _READY_TIMEOUT_S
        while not self._ready.is_set():
            if self._failed or self._closed:
                raise unavailable()
            if loop.time() >= deadline:
                raise unavailable("Listener stream belum siap")
            self._state.clear()
            with contextlib.suppress(TimeoutError):
                # Wait in this task so a wake cannot mask request cancellation.
                async with asyncio.timeout_at(deadline):
                    await self._state.wait()

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._ready.clear()
        self._state.set()
        for subscribers in list(self._filters.values()):
            for subscription in subscribers:
                subscription.closed.set()

        tasks = [
            task
            for task in (self._listener_task, self._refresh_task)
            if task is not None
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        connection = self._listener_conn
        self._listener_conn = None
        self.listener_pid = None
        if connection is not None:
            with contextlib.suppress(Exception):
                await connection.close()
        self._filters.clear()
        self._dirty.clear()
        self._retry_keys.clear()
        self._key_failures.clear()
        self._refresh_windows.clear()

    # refresh loop

    def _mark_dirty(
        self, keys, *, immediate: bool = False, coalesce_s: float | None = None
    ) -> None:
        new = {key for key in keys if key in self._filters} - self._dirty
        if not new:
            return
        self._dirty |= new
        now = time.monotonic()
        if self._coalesce_from is None:
            self._coalesce_from = now
        if immediate:
            self._coalesce_from = min(self._coalesce_from, now - self._coalesce_s)
        elif coalesce_s is not None:
            # Camera/heartbeat broadcasts are O(filters); give them a wider
            # quiet window than per-zone detection signals.
            self._coalesce_from = max(
                self._coalesce_from, now + max(0.0, coalesce_s) - self._coalesce_s
            )
        self._wake.set()

    def _notification_keys(self, payload: str) -> set[int | None]:
        payload = payload.strip()
        if payload == "":
            return set(self._filters)
        zones: set[int | None] = set()
        for part in payload.split(","):
            try:
                zones.add(int(part))
            except ValueError:
                return set(self._filters)
        # Detections in those zones change those filters and the global filter only.
        zones.add(None)
        return zones

    def _promote_due(self) -> None:
        now = time.monotonic()
        if self._retry_at is not None and now >= self._retry_at:
            self._retry_at = None
            self._mark_dirty(self._retry_keys)
            self._retry_keys.clear()
        if self._refresh_windows:
            wall_now = self._now()
            due = {
                key
                for key, (as_of, deadline) in self._refresh_windows.items()
                if not as_of <= wall_now < deadline
            }
            for key in due:
                del self._refresh_windows[key]
            self._mark_dirty(due, immediate=True)

    def _next_timeout(self) -> float | None:
        now = time.monotonic()
        # A failed pass must not be bypassed by a fresh NOTIFY; otherwise the
        # three-failure budget collapses and an unhealthy DB is hammered.
        if self._retry_at is not None:
            return max(0.0, self._retry_at - now)
        waits: list[float] = []
        if self._dirty:
            base = self._coalesce_from if self._coalesce_from is not None else now
            waits.append(base + self._coalesce_s - now)
        if self._refresh_windows:
            # Re-check the wall clock at least once a minute; only affected
            # filters need a query after a jump.
            next_due = min(deadline for _, deadline in self._refresh_windows.values())
            remaining = (next_due - self._now()).total_seconds()
            waits.append(min(60.0, max(0.0, remaining)))
        if not waits:
            return None
        return max(0.0, min(waits))

    async def _refresh_loop(self) -> None:
        while True:
            try:
                self._promote_due()
                timeout = self._next_timeout()
                if timeout is not None and timeout <= 0:
                    await self._run_pass()
                    continue
                self._wake.clear()
                try:
                    if timeout is None:
                        await self._wake.wait()
                    else:
                        await asyncio.wait_for(self._wake.wait(), timeout)
                except TimeoutError:
                    pass
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # A failed pass must not kill the only refresh task silently.
                logger.exception(
                    "%s: snapshot refresh loop failed: %s",
                    self.application_name,
                    type(exc).__name__,
                )
                self._query_failed()
                await asyncio.sleep(self._query_timeout_s)

    async def _run_pass(self) -> None:
        # Prune orphaned keys first: a released zone must never keep the loop
        # busy without an I/O await (event-loop starvation).
        self._dirty.intersection_update(self._filters)
        if not self._dirty:
            self._coalesce_from = None
            return
        filter_groups = {key: self._filters[key] for key in self._dirty}
        self._dirty.clear()
        self._coalesce_from = None
        # Freeze the audience before I/O. A subscriber that registers during the
        # query gets its own dirty pass; it must not receive a pre-registration frame.
        subscribers_by_key = {key: group.copy() for key, group in filter_groups.items()}

        as_of = self._now()
        day = wib_day(as_of)
        generation = self._generation
        semaphore = asyncio.Semaphore(_MAX_CONCURRENT_READS)

        async def read(zone_id: int | None):
            async with semaphore:
                return await asyncio.wait_for(
                    asyncio.to_thread(self._read_rows, zone_id, as_of),
                    timeout=self._query_timeout_s + 0.5,
                )

        results = await asyncio.gather(
            *(read(key) for key in filter_groups), return_exceptions=True
        )
        # A filter may disappear and reopen with the same key during I/O.
        # Only the original live group can inherit this pass's deadline or failure.
        success = []
        failed = []
        invalid = []
        for key, result in zip(filter_groups, results):
            if self._filters.get(key) is not filter_groups[key]:
                continue
            if isinstance(result, _InvalidZone):
                invalid.append((key, result))
            elif isinstance(result, BaseException):
                failed.append(key)
            else:
                success.append((key, result))
        if not success and not failed and not invalid:
            return

        if generation == self._generation:
            # An invalid filter is terminal even if the WIB day rolls over.
            for key, result in invalid:
                self._invalidate_filter(key, subscribers_by_key[key], result.message)

        wall_now = self._now()
        if generation != self._generation or wall_now < as_of or wib_day(wall_now) != day:
            # Epoch/day change or clock rewind: recompute instead of publishing.
            self._retry_at = None
            self._retry_keys.clear()
            self._mark_dirty(
                (
                    key
                    for key, group in filter_groups.items()
                    if self._filters.get(key) is group
                ),
                immediate=True,
            )
            return

        midnight = wib_day_bounds(day)[1]
        recovering = self._failures > 0 or not self._query_healthy
        for key, (rows, pending_at) in success:
            group = filter_groups[key]
            audience = {
                subscription
                for subscription in subscribers_by_key[key] & group
                if not subscription.closed.is_set()
            }
            self._publish(audience, rows, day=day, as_of=as_of, recovering=recovering)

            self._key_failures.pop(key, None)
            if any(not subscription.closed.is_set() for subscription in group):
                deadline = (
                    min(midnight, pending_at + datetime.resolution)
                    if pending_at is not None
                    else midnight
                )
                self._refresh_windows[key] = (as_of, deadline)
            else:
                self._refresh_windows.pop(key, None)

        for key in failed:
            failures = min(_FAILURE_BUDGET, self._key_failures.get(key, 0) + 1)
            self._key_failures[key] = failures
            group = filter_groups[key]
            if failures == _FAILURE_BUDGET:
                for subscription in subscribers_by_key[key] & group:
                    subscription.closed.set()

            has_audience = any(
                not subscription.closed.is_set() for subscription in group
            )
            if failures == _FAILURE_BUDGET or not has_audience:
                self._refresh_windows.pop(key, None)
            else:
                self._refresh_windows.setdefault(key, (as_of, midnight))
            self._retry_keys.add(key)
            self._mark_dirty({key})

        if failed:
            self._retry_at = time.monotonic() + self._query_timeout_s
        else:
            self._retry_at = None
            self._retry_keys.clear()

        # Reset the shared streak only after handling both result sets.
        # An encoding error after a successful read is still a loop failure.
        self._failures = 0
        if success:
            self._query_healthy = True

    def _query_failed(self) -> None:
        self._failures += 1
        self._retry_at = time.monotonic() + self._query_timeout_s
        self._retry_keys.update(self._filters)
        if self._failures >= _FAILURE_BUDGET and self._query_healthy:
            self._query_healthy = False
            logger.warning(
                "%s: snapshot refresh loop failed %d times; closing local streams",
                self.application_name,
                self._failures,
            )
            for subscribers in self._filters.values():
                for subscription in subscribers:
                    subscription.closed.set()

    def _read_rows(
        self, zone_id: int | None, as_of: datetime
    ) -> tuple[Any, datetime | None] | _InvalidZone:
        """Read one filter in a worker thread; also return the next due time."""
        raise NotImplementedError

    def _publish(
        self,
        audience: set[Subscription],
        result: Any,
        *,
        day: date,
        as_of: datetime,
        recovering: bool,
    ) -> None:
        """Encode and queue one successful read for its still-open audience."""
        raise NotImplementedError

    def _apply_timeout(self, session: Session) -> None:
        milliseconds = max(1, int(self._query_timeout_s * 1000))
        session.execute(
            text("SELECT set_config('statement_timeout', :value, true)"),
            {"value": str(milliseconds)},
        )

    async def _listen_loop(self) -> None:
        backoff = _BACKOFF_MIN_S
        while True:
            try:
                connection, pid = await self._open_listener()
            except asyncio.CancelledError:
                raise
            # The supervisor retries startup failures without logging connection details.
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "%s: listener connect failed: %s",
                    self.application_name,
                    type(exc).__name__,
                )
                self._listener_failed()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, _BACKOFF_MAX_S)
                continue

            self._listener_conn = connection
            self.listener_pid = pid
            self._listener_was_ready = True
            self._failed = False
            self._generation += 1
            self._ready.set()
            self._state.set()
            logger.info("%s: listener ready on pid=%s", self.application_name, pid)
            backoff = _BACKOFF_MIN_S

            notifier = None
            try:
                notifier = connection.notifies(timeout=_NOTIFY_TIMEOUT_S)
                while True:
                    note = await anext(notifier, None)
                    if note is None:
                        # The generator deadline elapsed: prove LISTEN is still
                        # alive, then start a fresh deadline.
                        await notifier.aclose()
                        await self._probe_listener(connection)
                        notifier = connection.notifies(timeout=_NOTIFY_TIMEOUT_S)
                        continue
                    self._on_notify(note.channel, note.payload)
            except asyncio.CancelledError:
                raise
            # Even unexpected failures must invalidate subscribers before reconnecting.
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "%s: listener lost: %s", self.application_name, type(exc).__name__
                )
            finally:
                if notifier is not None:
                    with contextlib.suppress(BaseException):
                        await notifier.aclose()
                self._listener_conn = None
                self.listener_pid = None
                with contextlib.suppress(Exception):
                    await connection.close()

            if self._closed:
                return
            self._listener_failed()
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, _BACKOFF_MAX_S)

    def _listener_failed(self) -> None:
        self._generation += 1
        self._ready.clear()
        if self._listener_was_ready:
            self._failed = True
        for subscribers in self._filters.values():
            for subscription in subscribers:
                subscription.closed.set()
        self._state.set()

    def _on_notify(self, channel: str, payload: str) -> None:
        keys = self._notification_keys(payload)
        if payload.strip():
            self._mark_dirty(keys)
        else:
            self._mark_dirty(keys, coalesce_s=_BROADCAST_COALESCE_S)

    async def _open_listener(self) -> tuple[psycopg.AsyncConnection, int]:
        args, kwargs = self._engine.dialect.create_connect_args(self._engine.url)
        kwargs.setdefault("connect_timeout", _CONNECT_TIMEOUT_S)
        connection = await psycopg.AsyncConnection.connect(
            *args,
            **kwargs,
            autocommit=True,
            application_name=f"{self.application_name}-{uuid4().hex[:12]}",
        )
        try:
            await asyncio.wait_for(
                connection.execute(
                    sql.SQL("SET statement_timeout = {}").format(
                        sql.Literal(int(_PROBE_TIMEOUT_S * 1000))
                    )
                ),
                _PROBE_TIMEOUT_S,
            )
            for channel in self.channels:
                await asyncio.wait_for(
                    connection.execute(
                        sql.SQL("LISTEN {}").format(sql.Identifier(channel))
                    ),
                    _PROBE_TIMEOUT_S,
                )
            return connection, await self._probe_listener(connection)
        except BaseException:
            with contextlib.suppress(Exception):
                await connection.close()
            raise

    async def _probe_listener(self, connection: psycopg.AsyncConnection) -> int:
        cursor = await asyncio.wait_for(
            connection.execute(
                "SELECT pg_backend_pid(), ARRAY(SELECT pg_listening_channels())"
            ),
            _PROBE_TIMEOUT_S,
        )
        row = await asyncio.wait_for(cursor.fetchone(), _PROBE_TIMEOUT_S)
        if row is None or not set(self.channels).issubset(row[1] or ()):
            raise RuntimeError("LISTEN vanished from the listener session")
        return row[0]


class CameraEventStream(NotifyStream):
    """Camera event count snapshots, one group per zone filter."""

    def _read_rows(
        self, zone_id: int | None, as_of: datetime
    ) -> tuple[list[dict], datetime | None] | _InvalidZone:
        with self._read_gate.slot(self._query_timeout_s + 0.5):
            if self._closed:
                return [], None
            with Session(self._engine) as session:
                session.connection(
                    execution_options={"isolation_level": "REPEATABLE READ"}
                )
                self._apply_timeout(session)
                if zone_id is not None:
                    try:
                        master.ensure_zone(session, zone_id)
                    except AppError as exc:
                        if exc.status_code != 404 or exc.code != "NOT_FOUND":
                            raise
                        return _InvalidZone(exc.message)
                rows = camera_event_counts(
                    session,
                    period="today",
                    start_date=None,
                    end_date=None,
                    zone_id=zone_id,
                    as_of=as_of,
                )
                detected_at = col(Detection.detected_at)
                midnight = wib_day_bounds(wib_day(as_of))[1]
                pending = select(detected_at).where(
                    detected_at >= as_of, detected_at < midnight
                )
                if zone_id is not None:
                    pending = pending.where(col(Detection.zone_id) == zone_id)
                return rows, session.scalar(pending.order_by(detected_at).limit(1))

    def _publish(
        self,
        audience: set[Subscription],
        result: list[dict],
        *,
        day: date,
        as_of: datetime,
        recovering: bool,
    ) -> None:
        if audience:
            snapshot = Snapshot(
                day=day, as_of=as_of, frame=_encode_snapshot_frame(result)
            )
            for subscription in audience:
                _offer(subscription, snapshot)
        elif recovering:
            # Prove the encoder recovered even if every recipient closed.
            _encode_snapshot_frame(result)

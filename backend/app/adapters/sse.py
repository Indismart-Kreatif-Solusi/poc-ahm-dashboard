"""Authenticated SSE adapter for camera event counts and live events.

The route closes its request session before returning this response, so the
adapter owns admission, the first-snapshot wait, and the recheck session. It
reads ``http.disconnect`` for the whole response lifetime and writes the ASGI
response itself, so a client that closes during or just after the first frame
cannot pin a subscription slot.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from datetime import datetime
from typing import Protocol, cast

from fastapi import Request
from fastapi.sse import format_sse_event
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.core.errors import BEARER_CHALLENGE, AppError, error_json
from app.core.time import now_utc, wib_day
from app.deps import validate_access_payload
from app.services.camera_event_stream import (
    CameraEventStream,
    Snapshot,
    Subscription,
    unavailable,
)
from app.services.event_stream import EventStream

logger = logging.getLogger(__name__)

KEEPALIVE = format_sse_event(comment="keepalive")


def c6_stream(request: Request) -> CameraEventStream:
    """Typed access to the lifespan-owned stream; fail with a clear 500."""
    stream = getattr(request.state, "c6_stream", None)
    if stream is None:
        raise AppError(500, "INTERNAL_ERROR", "C6 stream tidak siap")
    return cast(CameraEventStream, stream)


def live_stream(request: Request) -> EventStream:
    """Typed access to the lifespan-owned stream; fail with a clear 500."""
    stream = getattr(request.state, "live_stream", None)
    if stream is None:
        raise AppError(500, "INTERNAL_ERROR", "Stream peristiwa tidak siap")
    return cast(EventStream, stream)


def _token_expired() -> AppError:
    return AppError(401, "TOKEN_EXPIRED", "Token kedaluwarsa")


class _ValidateGate(Protocol):
    def slot(self, timeout: float | None = None) -> AbstractContextManager: ...


class _SubscriptionSource(Protocol):
    @property
    def engine(self) -> Engine | None: ...

    @property
    def validate_gate(self) -> _ValidateGate | None: ...

    @property
    def validate_semaphore(self) -> asyncio.Semaphore | None: ...

    def subscribe(
        self, *, zone_id: int | None, user_id: int
    ) -> AbstractAsyncContextManager[Subscription]: ...

    def refresh(self, zone_id: int | None) -> None: ...


class CameraEventStreamResponse(StreamingResponse):
    """SSE response that admits, rechecks, and releases its own subscription."""

    def __init__(
        self,
        stream: _SubscriptionSource,
        *,
        zone_id: int | None,
        user_id: int,
        access_payload: dict,
        keepalive_s: float = 15,
        recheck_s: float = 15,
        send_timeout_s: float = 5,
        initial_timeout_s: float = 10,
        validate_timeout_s: float = 2,
        now: Callable[[], datetime] = now_utc,
    ) -> None:
        self._stream = stream
        self._zone_id = zone_id
        self._user_id = user_id
        self._access_payload = access_payload
        self._engine = stream.engine
        self._validate_gate = stream.validate_gate
        self._validate_semaphore = stream.validate_semaphore
        self._keepalive_s = float(keepalive_s)
        self._recheck_s = float(recheck_s)
        self._send_timeout_s = float(send_timeout_s)
        self._initial_timeout_s = float(initial_timeout_s)
        self._validate_timeout_s = float(validate_timeout_s)
        self._now = now
        super().__init__(
            self._empty(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-store, no-transform",
                "X-Accel-Buffering": "no",
            },
        )

    @staticmethod
    async def _empty():
        return
        yield  # pragma: no cover - constructor placeholder; body is written manually

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        loop = asyncio.get_running_loop()

        async def guarded_send(
            message, before: float, exp_remaining: float | None = None
        ) -> bool:
            deadline = before + self._send_timeout_s
            if exp_remaining is not None:
                deadline = min(deadline, before + exp_remaining)
            try:
                async with asyncio.timeout_at(deadline):
                    await send(message)
            except TimeoutError:
                if message["type"] == "http.response.start":
                    raise
                logger.warning("SSE send blocked; closing stream")
                return False
            return True

        disconnected = asyncio.Event()

        async def watch_disconnect() -> None:
            try:
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        disconnected.set()
                        return
            except Exception:  # noqa: BLE001 - receive failure means the client is gone
                disconnected.set()

        # Admission is request-local; the service owns its shared LISTEN task.
        context = self._stream.subscribe(zone_id=self._zone_id, user_id=self._user_id)
        watcher = asyncio.create_task(watch_disconnect())
        # Bound admission and every replacement wait, but not an attempted 200.
        initial_deadline = loop.time() + self._initial_timeout_s
        timely_rejection = False

        async def admit() -> Subscription:
            nonlocal timely_rejection
            try:
                return await context.__aenter__()
            except AppError:
                # Use rejection time, not when the parent gets to select it.
                timely_rejection = loop.time() < initial_deadline
                raise

        entry = asyncio.create_task(admit())
        entry_cleaned = False

        async def release_entry() -> None:
            nonlocal entry_cleaned
            if entry_cleaned:
                return
            entry_cleaned = True
            # Failed or cancelled admission rolls back its own reservation.
            if not entry.cancelled() and entry.exception() is None:
                await context.__aexit__(None, None, None)

        try:
            try:
                try:
                    async with asyncio.timeout_at(initial_deadline):
                        await asyncio.wait(
                            (entry, watcher), return_when=asyncio.FIRST_COMPLETED
                        )
                except TimeoutError:
                    if not timely_rejection:
                        raise
                finally:
                    if not entry.done():
                        entry.cancel()
                        await asyncio.gather(entry, return_exceptions=True)
                if disconnected.is_set():
                    return
                if not timely_rejection and loop.time() >= initial_deadline:
                    # The timer callback may not have run yet.
                    raise TimeoutError
                subscription = entry.result()
                while not disconnected.is_set():
                    exp_remaining = self._check_first(subscription, self._now())
                    wait = initial_deadline - loop.time()
                    if wait <= 0:
                        raise TimeoutError
                    if exp_remaining is not None:
                        wait = min(wait, exp_remaining)
                    _, first = await self._next_event(subscription, wait, disconnected)
                    if disconnected.is_set():
                        return
                    if not isinstance(first, Snapshot):
                        continue
                    headers = self.raw_headers
                    before = loop.time()
                    now = self._now()
                    exp_remaining = self._check_first(subscription, now)
                    if loop.time() >= initial_deadline:
                        raise TimeoutError
                    if self._snapshot_current(subscription, first, now):
                        break
                else:
                    return
            except (TimeoutError, AppError) as exc:
                await release_entry()
                if disconnected.is_set():
                    return
                remaining = self._expiry_remaining(self._now())
                if remaining is not None and remaining <= 0:
                    error = _token_expired()
                elif isinstance(exc, TimeoutError):
                    error = unavailable("Snapshot peristiwa belum tersedia")
                else:
                    error = exc
                await self._error(scope, receive, send, disconnected, error)
                return

            try:
                await guarded_send(
                    {"type": "http.response.start", "status": 200, "headers": headers},
                    before,
                    exp_remaining,
                )
            except TimeoutError:
                # The transport may already have committed the 200.
                logger.warning("SSE response start blocked; closing stream")
                return

            body = self._body(subscription, first, disconnected)
            try:
                async for chunk in body:
                    before = loop.time()
                    now = self._now()
                    exp_remaining = self._expiry_remaining(now)
                    if exp_remaining is not None and exp_remaining <= 0:
                        break
                    if isinstance(chunk, Snapshot):
                        if not self._snapshot_current(subscription, chunk, now):
                            continue
                        chunk = chunk.frame
                    if not await guarded_send(
                        {
                            "type": "http.response.body",
                            "body": chunk,
                            "more_body": True,
                        },
                        before,
                        exp_remaining,
                    ):
                        break
            finally:
                await body.aclose()
            if not disconnected.is_set():
                await guarded_send(
                    {"type": "http.response.body", "body": b"", "more_body": False},
                    loop.time(),
                )
        finally:
            try:
                await release_entry()
            finally:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)

    async def _error(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        disconnected: asyncio.Event,
        exc: AppError,
    ) -> None:
        response = error_json(
            exc.status_code,
            exc.code,
            exc.message,
            headers=BEARER_CHALLENGE if exc.status_code == 401 else None,
        )

        async def send_if_connected(message) -> None:
            if not disconnected.is_set():
                await send(message)

        try:
            async with asyncio.timeout(self._send_timeout_s):
                await response(scope, receive, send_if_connected)
        except TimeoutError:
            logger.warning("SSE error response blocked; closing stream")

    def _check_first(self, subscription: Subscription, now: datetime) -> float | None:
        exp_remaining = self._expiry_remaining(now)
        if exp_remaining is not None and exp_remaining <= 0:
            raise _token_expired()
        if subscription.closed.is_set():
            if subscription.zone_not_found is not None:
                raise AppError(404, "NOT_FOUND", subscription.zone_not_found)
            raise AppError(503, "SERVICE_UNAVAILABLE", "Stream peristiwa terputus")
        return exp_remaining

    def _snapshot_current(
        self, subscription: Subscription, snapshot: Snapshot, now: datetime
    ) -> bool:
        if snapshot.day == wib_day(now) and snapshot.as_of <= now:
            return True
        self._stream.refresh(subscription.zone_id)
        return False

    async def _body(
        self,
        subscription: Subscription,
        first: Snapshot,
        disconnected: asyncio.Event,
    ) -> AsyncGenerator[Snapshot | bytes, None]:
        loop = asyncio.get_running_loop()
        keepalive_at = loop.time() + self._keepalive_s
        recheck_at = loop.time() + self._recheck_s
        snapshot: Snapshot | bytes | None = first
        while True:
            if disconnected.is_set():
                return
            now = loop.time()
            if subscription.closed.is_set():
                # A close can race the pending/first snapshot; send nothing more.
                return
            exp_remaining = self._expiry_remaining(self._now())
            if exp_remaining is not None and exp_remaining <= 0:
                return
            # Keepalive wins a tie: recheck can block for up to two seconds and
            # would otherwise stretch the first idle gap past proxy read timeouts.
            if keepalive_at <= now:
                yield KEEPALIVE
                keepalive_at = loop.time() + self._keepalive_s
                continue
            if recheck_at <= now:
                # A due recheck must succeed before sending a pending snapshot.
                if not await self._recheck():
                    return
                recheck_at = loop.time() + self._recheck_s
                continue
            if snapshot is not None:
                yield snapshot
                snapshot = None
                continue
            deadline = min(keepalive_at, recheck_at)
            if exp_remaining is not None:
                deadline = min(deadline, now + exp_remaining)
            kind, snapshot = await self._next_event(
                subscription, deadline - now, disconnected
            )
            if kind in ("closed", "disconnect"):
                return

    async def _next_event(
        self,
        subscription: Subscription,
        timeout: float,
        disconnected: asyncio.Event,
    ) -> tuple[str, Snapshot | bytes | None]:
        getter = asyncio.ensure_future(subscription.snapshots.get())
        closed = asyncio.ensure_future(subscription.closed.wait())
        watched = asyncio.ensure_future(disconnected.wait())
        tasks = {getter, closed, watched}
        try:
            done, _ = await asyncio.wait(
                tasks,
                timeout=max(0.0, timeout),
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        if watched in done:
            return "disconnect", None
        if closed in done:
            return "closed", None
        if getter in done:
            return "snapshot", getter.result()
        return "timeout", None

    # auth recheck

    def _expiry_remaining(self, now: datetime) -> float | None:
        exp = self._access_payload.get("exp")
        if exp is None:
            return None
        return float(exp) - now.timestamp()

    async def _recheck(self) -> bool:
        async def work() -> None:
            if self._validate_semaphore is None:
                await asyncio.to_thread(self._validate)
                return
            # Acquire before submitting: a cancelled wait_for must not leave a
            # queued validation thread behind.
            async with self._validate_semaphore:
                await asyncio.to_thread(self._validate)

        try:
            await asyncio.wait_for(work(), self._validate_timeout_s)
        except TimeoutError:
            logger.warning("SSE recheck timed out; closing stream")
            return False
        except AppError:
            logger.warning("SSE recheck refused; closing stream")
            return False
        # Any verification failure must close the stream; log no auth or DB details.
        except Exception as exc:  # noqa: BLE001
            logger.warning("SSE recheck failed: %s", type(exc).__name__)
            return False
        return True

    def _validate(self) -> None:
        if self._engine is None:
            raise RuntimeError("C6 engine tidak tersedia")
        gate = (
            self._validate_gate.slot(self._validate_timeout_s + 0.5)
            if self._validate_gate is not None
            else contextlib.nullcontext()
        )
        with gate, Session(self._engine) as session:
            # Bound the worker query too: cancelling the await does not stop
            # the thread, so a hung SELECT must release its pooled connection.
            milliseconds = max(1, int(self._validate_timeout_s * 1000))
            session.execute(
                text("SELECT set_config('statement_timeout', :value, true)"),
                {"value": str(milliseconds)},
            )
            validate_access_payload(session, self._access_payload)


__all__ = ["CameraEventStreamResponse", "c6_stream", "live_stream"]

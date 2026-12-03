"""Authenticated SSE adapter for camera event counts.

The route closes its request session before returning this response, so the
adapter owns admission, the first-snapshot wait, and the recheck session. It
reads ``http.disconnect`` for the whole response lifetime and writes the ASGI
response itself, so a client that closes during or just after the first frame
cannot pin a subscription slot.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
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

logger = logging.getLogger(__name__)

KEEPALIVE = format_sse_event(comment="keepalive")


def c6_stream(request: Request) -> CameraEventStream:
    """Typed access to the lifespan-owned stream; fail with a clear 500."""
    stream = getattr(request.state, "c6_stream", None)
    if stream is None:
        raise AppError(500, "INTERNAL_ERROR", "C6 stream tidak siap")
    return cast(CameraEventStream, stream)


class _ClientDisconnected(Exception):
    """The client left before headers; nothing may be sent."""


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
        self._blocked = False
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
        async def guarded_send(message) -> None:
            try:
                await asyncio.wait_for(send(message), self._send_timeout_s)
            except TimeoutError:
                self._blocked = True
                if message["type"] == "http.response.start":
                    raise
                logger.warning("SSE send blocked; closing stream")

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

        watcher = asyncio.create_task(watch_disconnect())
        context = self._stream.subscribe(zone_id=self._zone_id, user_id=self._user_id)
        try:
            try:
                # One deadline covers admission plus the first snapshot so a slow
                # listener never stretches the pre-header wait past this bound.
                async with asyncio.timeout(self._initial_timeout_s):
                    subscription = await context.__aenter__()
                    first = await self._first(subscription, disconnected)
            except TimeoutError:
                await self._error(
                    scope,
                    receive,
                    send,
                    unavailable("Snapshot peristiwa belum tersedia"),
                )
                return
            except _ClientDisconnected:
                return
            except AppError as exc:
                await self._error(scope, receive, send, exc)
                return

            if disconnected.is_set():
                return
            try:
                # Recheck after admission and the first frame, immediately before
                # the irreversible 200, so a close in that window is not a 200 body.
                self._check_first(subscription)
            except AppError as exc:
                await self._error(scope, receive, send, exc)
                return

            try:
                await guarded_send(
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": self.raw_headers,
                    }
                )
            except TimeoutError:
                logger.warning("SSE response start blocked; closing stream")
                return

            body = self._body(subscription, first, disconnected)
            try:
                async for chunk in body:
                    if self._blocked:
                        break
                    await guarded_send(
                        {
                            "type": "http.response.body",
                            "body": chunk,
                            "more_body": True,
                        }
                    )
            finally:
                await body.aclose()
            if not disconnected.is_set():
                await guarded_send(
                    {"type": "http.response.body", "body": b"", "more_body": False}
                )
        finally:
            # Release synchronously before any await: if the request task is
            # cancelled, a cancellation delivered in this block must not skip
            # the subscription release.
            await context.__aexit__(None, None, None)
            if not watcher.done():
                watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)

    async def _error(
        self, scope: Scope, receive: Receive, send: Send, exc: AppError
    ) -> None:
        response = error_json(
            exc.status_code,
            exc.code,
            exc.message,
            headers=BEARER_CHALLENGE if exc.status_code == 401 else None,
        )
        await response(scope, receive, send)

    # -- pre-header gate -------------------------------------------------

    async def _first(
        self, subscription: Subscription, disconnected: asyncio.Event
    ) -> Snapshot:
        while True:
            self._check_first(subscription)
            exp_remaining = self._expiry_remaining()
            wait = self._initial_timeout_s if exp_remaining is None else exp_remaining
            kind, snapshot = await self._next_event(
                subscription, max(0.0, wait), disconnected
            )
            if kind == "disconnect":
                raise _ClientDisconnected()
            # A snapshot that arrives at/after the gate re-check must not win:
            # otherwise the caller would send 200 and immediately close.
            self._check_first(subscription)
            if snapshot is not None:
                return snapshot

    def _check_first(self, subscription: Subscription) -> None:
        exp_remaining = self._expiry_remaining()
        if exp_remaining is not None and exp_remaining <= 0:
            raise AppError(401, "TOKEN_EXPIRED", "Token kedaluwarsa")
        if subscription.closed.is_set():
            raise AppError(503, "SERVICE_UNAVAILABLE", "Stream peristiwa terputus")

    # body

    async def _body(
        self,
        subscription: Subscription,
        first: Snapshot,
        disconnected: asyncio.Event,
    ):
        loop = asyncio.get_running_loop()
        keepalive_at = loop.time() + self._keepalive_s
        recheck_at = loop.time() + self._recheck_s
        snapshot: Snapshot | None = first
        while not self._blocked:
            if disconnected.is_set():
                return
            now = loop.time()
            if subscription.closed.is_set():
                # A close can race the pending/first snapshot; send nothing more.
                return
            exp_remaining = self._expiry_remaining()
            if exp_remaining is not None and exp_remaining <= 0:
                return
            # Keepalive wins a tie: recheck can block for up to two seconds and
            # would otherwise stretch the first idle gap past proxy read timeouts.
            if keepalive_at <= now:
                yield KEEPALIVE
                keepalive_at = loop.time() + self._keepalive_s
                continue
            if recheck_at <= now:
                # No data frame may leave before the recheck succeeds.
                if not await self._recheck():
                    return
                recheck_at = loop.time() + self._recheck_s
                continue
            if snapshot is not None:
                current, snapshot = snapshot, None
                if current.day == wib_day(self._now()):
                    yield current.frame
                else:
                    self._stream.refresh(subscription.zone_id)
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
    ) -> tuple[str, Snapshot | None]:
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

    def _expiry_remaining(self) -> float | None:
        exp = self._access_payload.get("exp")
        if exp is None:
            return None
        return float(exp) - self._now().timestamp()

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


__all__ = ["CameraEventStreamResponse", "c6_stream"]

import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import ExitStack, contextmanager, suppress
from datetime import datetime
from functools import partial
from threading import Event
from time import monotonic
from typing import TypeVar, cast

from anyio import (
    CancelScope,
    CapacityLimiter,
    Semaphore,
    WouldBlock,
    fail_after,
    to_thread,
)
from anyio.lowlevel import checkpoint_if_cancelled
from fastapi import Request
from psycopg.errors import ConnectionTimeout, QueryCanceled
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.responses import Response
from starlette.types import Message, Receive, Scope, Send

from app.core.errors import BEARER_CHALLENGE, AppError
from app.database import DatabaseIOTimeout, get_session, limit_database_io
from app.deps import use_repeatable_read, validate_access_payload
from app.schemas.detections import DetectionExportQuery
from app.services.detection_csv import iter_csv_chunks
from app.services.detections import detection_date_bounds, open_export_rows

_BATCH_ROWS = 512
_CHUNK_BYTES = 64 * 1024
_STATEMENT_TIMEOUT_MS = 15_000
_IO_TIMEOUT_SECONDS = 17.0
_CLEANUP_TIMEOUT_SECONDS = 2.0
_TOTAL_TIMEOUT_SECONDS = 120.0
_SEND_TIMEOUT_SECONDS = 5.0
_T = TypeVar("_T")


def _acquire_export_slot(request: Request) -> Semaphore:
    # ponytail: one export per process protects the shared database pool.
    slot = cast(Semaphore, request.state.detection_export_slot)
    try:
        slot.acquire_nowait()
    except WouldBlock:
        raise AppError(503, "SERVICE_UNAVAILABLE", "Ekspor deteksi lain sedang berjalan") from None
    return slot


class _ExportStopped(Exception):
    pass


async def _run_sync(call: Callable[[], _T], *, stopped: Event | None = None) -> _T:
    gate: Future[None] | None = None
    if stopped is None:
        # Disposal must not queue behind workers waiting to check out from this pool.
        work = asyncio.create_task(to_thread.run_sync(call, limiter=CapacityLimiter(1)))
    else:
        await checkpoint_if_cancelled()
        pending: Future[None] = Future()
        gate = pending

        def run() -> _T:
            if not pending.set_running_or_notify_cancel() or stopped.is_set():
                raise _ExportStopped
            return call()

        work = asyncio.create_task(to_thread.run_sync(run))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        if stopped is not None:
            stopped.set()
        # Cancellation wins only while the operation is still queued. If the
        # worker won the handshake, join it before releasing its resources.
        if gate is not None and gate.cancel():
            work.cancel()
        # Never close or return the connection while a DB worker still uses it.
        with CancelScope(shield=True):
            while not work.done():
                try:
                    await asyncio.wait((work,))
                except asyncio.CancelledError:
                    continue
            if not work.cancelled():
                work.exception()
        raise


async def _watch_disconnect(receive: Receive, transfer: CancelScope, stopped: Event) -> None:
    while (await receive())["type"] != "http.disconnect":
        pass
    stopped.set()
    transfer.cancel()


class DetectionExportResponse(Response):
    media_type = "text/csv"

    def __init__(
        self,
        request: Request,
        query: DetectionExportQuery,
        payload: dict,
        *,
        as_of: datetime,
    ) -> None:
        self._request = request
        self._query = query
        self._payload = payload
        self._bounds = detection_date_bounds(query, as_of)
        self._database: ExitStack | None = None
        super().__init__(headers={"Cache-Control": "no-store"})
        del self.headers["content-length"]

    def _close_database(self) -> None:
        database, self._database = self._database, None
        if database is not None:
            # Cursor close and rollback share one cumulative cleanup budget.
            with limit_database_io(monotonic() + _CLEANUP_TIMEOUT_SECONDS, _CLEANUP_TIMEOUT_SECONDS):
                database.close()

    def _prepare(self, check: Callable[[], None]) -> tuple[str, Iterator[bytes], bytes]:
        check()
        provider = self._request.app.dependency_overrides.get(get_session, get_session)
        self._database = database = ExitStack()
        session = database.enter_context(contextmanager(provider)())
        if provider is not get_session:
            # As before, release even an override that lent the export a session.
            database.callback(session.close)
        check()
        use_repeatable_read(session)
        check()
        # SET LOCAL does not pick the repeatable-read snapshot before the auth recheck.
        session.execute(text(f"SET LOCAL statement_timeout = {_STATEMENT_TIMEOUT_MS}")).close()
        check()
        try:
            validate_access_payload(session, self._payload)
        except AppError as exc:
            if exc.status_code == 401:
                exc.headers = BEARER_CHALLENGE
            raise
        start, end, rows = database.enter_context(open_export_rows(
            session, self._query, bounds=self._bounds, before_sql=check,
            media_base_url=self._request.state.detection_media_base_url, batch_rows=_BATCH_ROWS,
        ))
        first = next(rows, None)  # DECLARE does not necessarily execute the query; FETCH does.
        check()

        def remaining_rows():
            if first is not None:
                yield first
            yield from rows
            # The last CSV bytes may still be buffered when the result is exhausted.
            self._close_database()

        chunks = iter_csv_chunks(remaining_rows(), chunk_bytes=_CHUNK_BYTES)
        return f"history-deteksi_{start.isoformat()}_{end.isoformat()}.csv", chunks, next(chunks)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_part(message: Message) -> None:
            with fail_after(_SEND_TIMEOUT_SECONDS):
                await send(message)

        stopped = Event()
        deadline = monotonic() + _TOTAL_TIMEOUT_SECONDS

        def check() -> None:
            if stopped.is_set():
                raise _ExportStopped
            if monotonic() >= deadline:
                raise TimeoutError

        def db_work(call: Callable[[], _T]) -> _T:
            with limit_database_io(deadline, _IO_TIMEOUT_SECONDS):
                return call()

        slot = _acquire_export_slot(self._request)
        started = False
        with CancelScope() as transfer:
            watcher = asyncio.create_task(_watch_disconnect(receive, transfer, stopped))
            try:
                with fail_after(_TOTAL_TIMEOUT_SECONDS):
                    filename, chunks, first_chunk = await _run_sync(
                        partial(db_work, partial(self._prepare, check)), stopped=stopped,
                    )
                    check()
                    chunk: bytes | None = first_chunk
                    self.headers["content-disposition"] = f'attachment; filename="{filename}"'
                    started = True
                    await send_part({"type": "http.response.start", "status": 200, "headers": self.raw_headers})
                    while chunk is not None:
                        await send_part({"type": "http.response.body", "body": chunk, "more_body": True})
                        chunk = await _run_sync(partial(db_work, partial(next, chunks, None)), stopped=stopped)
                    await send_part({"type": "http.response.body", "body": b"", "more_body": False})
            except _ExportStopped:
                # The disconnect watcher can stop the worker before the caller
                # receives the transfer scope's cancellation.
                pass
            except (TimeoutError, PoolTimeoutError, ConnectionTimeout, DBAPIError) as exc:
                if started or (isinstance(exc, DBAPIError) and not isinstance(exc.orig, (ConnectionTimeout, QueryCanceled))):
                    raise
                raise AppError(503, "SERVICE_UNAVAILABLE", "Waktu menyiapkan ekspor deteksi habis") from None
            finally:
                watcher.cancel()
                try:
                    with CancelScope(shield=True):
                        try:
                            if self._database is not None:
                                # The connection is already discarded; keep the transfer's original outcome.
                                with suppress(DatabaseIOTimeout):
                                    await _run_sync(self._close_database)
                        finally:
                            await asyncio.gather(watcher, return_exceptions=True)
                finally:
                    slot.release()

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, Literal, cast

import psycopg
from anyio import Semaphore
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ExceptionHandler, Receive, Scope, Send
from typing_extensions import TypedDict

from app.config import settings
from app.core.errors import (
    AppError,
    app_error_handler,
    http_exception_handler,
    integrity_handler,
    stale_data_handler,
    unhandled_handler,
    validation_handler,
)
from app.core.middleware import (
    MAX_BODY_BYTES,
    AuthMiddleware,
    BodyLimitMiddleware,
    BufferedBodyLimitMiddleware,
    LimitedCORSMiddleware,
)
from app.core.request_logging import RequestLoggingMiddleware, redact_exception_details
from app.database import engine
from app.routes import (
    area_map,
    auth,
    cameras,
    detections,
    occupancy,
    predictions,
    stream,
    violations,
    zones,
)
from app.services.camera_event_stream import CameraEventStream
from app.services.event_stream import EventStream

settings.validate_auth()
_ = settings.violations_night_shift  # Parse once at API setup, before serving requests.
_ = settings.predictions_band_pct

logging.basicConfig(format="%(message)s")
for logger in (
    logging.getLogger("uvicorn.error"),
    logging.getLogger("psycopg"),
    logging.getLogger("app.services.camera_event_stream"),
    cast(logging.Logger, engine.pool.logger),
):
    logger.addFilter(redact_exception_details)
# Psycopg's connection-attempt debug logs stringify driver diagnostics before logging.
logging.getLogger("psycopg").addFilter(lambda record: record.levelno > logging.DEBUG)

_HEALTH_DEADLINE_S = 2.5


async def _db_ping(db_engine: Engine, deadline: float) -> None:
    args, kwargs = db_engine.dialect.create_connect_args(db_engine.url)
    kwargs.update(connect_timeout=2, autocommit=True)
    connection: psycopg.AsyncConnection | None = None
    connect_error: Exception | None = None

    async def connect() -> None:
        # asyncio debug logs can include a task's result or exception.
        nonlocal connection, connect_error
        try:
            connection = await psycopg.AsyncConnection.connect(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - defer exception handling to the probe
            connect_error = exc

    connect_task = asyncio.create_task(connect())
    try:
        await asyncio.shield(connect_task)
    except asyncio.CancelledError:
        # Cancelling the await does not stop native DNS. Keep the probe slot
        # until connect finishes and discard any late connection without SQL.
        await asyncio.shield(connect_task)
        if connection is not None:
            await connection.close()
        raise
    if connect_error is not None:
        raise connect_error
    assert connection is not None
    try:
        # The probe can resume from connect before the request cancels it.
        if asyncio.get_running_loop().time() >= deadline:
            return
        await connection.execute("SET statement_timeout = '250ms'")
        await connection.execute("SELECT 1")
    finally:
        await connection.close()


class _HealthProbe:
    def __init__(self, db_engine: Engine) -> None:
        self._engine = db_engine
        self._task: asyncio.Task[str | None] | None = None
        self._closed = False

    def _probe_finished(self, task: asyncio.Task[str | None]) -> None:
        if self._task is task:
            self._task = None
        # The request can stop awaiting before driver cleanup finishes.
        if not task.cancelled():
            task.exception()

    @staticmethod
    def _cancel(task: asyncio.Task[str | None]) -> None:
        if not task.done() and not task.cancelling():
            task.cancel()

    async def check(self) -> str | None:
        if self._closed or (self._task is not None and not self._task.done()):
            return "ProbeUnavailable"

        unexpected_error: Exception | None = None

        async def run_probe() -> str | None:
            # asyncio debug logs can include a task's result or exception.
            nonlocal unexpected_error
            try:
                await _db_ping(self._engine, deadline)
            except psycopg.Error as exc:
                return type(exc).__name__
            except Exception as exc:  # noqa: BLE001 - re-raise on the request path if timely
                unexpected_error = exc
            return None

        loop = asyncio.get_running_loop()
        deadline = loop.time() + _HEALTH_DEADLINE_S
        task = asyncio.create_task(run_probe())
        self._task = task
        task.add_done_callback(self._probe_finished)
        try:
            # Do not wait for cancellation cleanup on the HTTP response path.
            done, _ = await asyncio.wait((task,), timeout=deadline - loop.time())
        except asyncio.CancelledError:
            self._cancel(task)
            raise
        # A completed task can become visible after the wait's timer fired.
        if not done or loop.time() >= deadline:
            self._cancel(task)
            return "TimeoutError"
        if task.cancelled():
            return "CancelledError"
        if unexpected_error is not None:
            raise unexpected_error
        return task.result()

    async def aclose(self) -> None:
        self._closed = True
        if (task := self._task) is not None:
            self._cancel(task)
            await asyncio.wait((task,))


@asynccontextmanager
async def _lifespan(_: FastAPI):
    detection_media_base_url = settings.require_detection_media_base_url()
    # Created eagerly but started lazily: no LISTEN session or task runs until
    # the first stream subscribes.
    c6_stream = CameraEventStream(engine)
    live_stream = EventStream(engine, media_base_url=detection_media_base_url)
    health_probe = _HealthProbe(engine)
    try:
        yield {
            "c6_stream": c6_stream,
            "live_stream": live_stream,
            "health_probe": health_probe,
            "detection_media_base_url": detection_media_base_url,
            "detection_export_slot": Semaphore(1),
        }
    finally:
        health_cleanup = asyncio.create_task(health_probe.aclose())
        try:
            await c6_stream.aclose()
        finally:
            try:
                await live_stream.aclose()
            finally:
                await health_cleanup


class _App(FastAPI):
    def __init__(self):
        super().__init__(
            title=settings.PROJECT_NAME, max_body_size=None, lifespan=_lifespan
        )
        cors = LimitedCORSMiddleware(
            super().__call__,
            allow_origins=[settings.FRONTEND_HOST],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["Content-Disposition"],
        )
        self._request_logging = RequestLoggingMiddleware(cors, self.routes)

    def openapi(self) -> dict[str, Any]:
        previous_schema = self.openapi_schema
        schema = super().openapi()
        paths = schema.get("paths")
        if schema is previous_schema or not paths:
            return schema

        # Match the full FastAPI artifact, not authored 422s that reuse its schema.
        automatic_422 = {
            "description": "Validation Error",
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/HTTPValidationError"}
                }
            },
        }
        component = "AppRequestValidationError"
        needs_validation_schema = False
        for path_item in paths.values():
            for method, operation in path_item.items():
                if method not in {
                    "get",
                    "put",
                    "post",
                    "delete",
                    "options",
                    "head",
                    "patch",
                    "trace",
                }:
                    continue
                responses = operation.get("responses")
                if not responses or responses.get("422") != automatic_422:
                    continue
                del responses["422"]
                if "400" in responses:
                    continue
                responses["400"] = {
                    "description": "Request validation failed",
                    "content": {
                        "application/json": {
                            "schema": {"$ref": f"#/components/schemas/{component}"}
                        }
                    },
                }
                needs_validation_schema = True

        if needs_validation_schema:
            schema["components"]["schemas"][component] = {
                "type": "object",
                "required": ["success", "error"],
                "properties": {
                    "success": {"type": "boolean", "const": False},
                    "error": {
                        "type": "object",
                        "required": ["code", "message"],
                        "properties": {
                            "code": {"type": "string", "const": "VALIDATION_ERROR"},
                            "message": {"type": "string"},
                            "details": {
                                "type": "array",
                                "minItems": 1,
                                "items": {
                                    "type": "object",
                                    "required": ["field", "message"],
                                    "properties": {
                                        "field": {"type": "string"},
                                        "message": {"type": "string"},
                                    },
                                },
                            },
                        },
                    },
                },
            }
        return schema

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._request_logging(scope, receive, send)


app = _App()

for exc_class, handler in (
    (AppError, app_error_handler),
    (RequestValidationError, validation_handler),
    (StarletteHTTPException, http_exception_handler),
    (IntegrityError, integrity_handler),
    (StaleDataError, stale_data_handler),
    (Exception, unhandled_handler),
):
    app.add_exception_handler(exc_class, cast(ExceptionHandler, handler))

app.add_middleware(BufferedBodyLimitMiddleware, max_bytes=MAX_BODY_BYTES)
app.add_middleware(AuthMiddleware)
app.add_middleware(BodyLimitMiddleware, max_bytes=MAX_BODY_BYTES)

for router in (
    auth.router,
    area_map.router,
    zones.router,
    cameras.router,
    detections.router,
    occupancy.router,
    violations.router,
    predictions.router,
    stream.router,
):
    app.include_router(router, prefix="/api/v1")


class HealthSuccess(TypedDict):
    status: Literal["ok"]


class HealthErrorDetail(TypedDict):
    code: Literal["INTERNAL_ERROR"]
    message: str


class HealthError(TypedDict):
    status: Literal["error"]
    success: Literal[False]
    error: HealthErrorDetail


@app.get(
    "/health",
    response_model=None,
    responses={
        200: {"model": HealthSuccess, "description": "Probe koneksi database berhasil"},
        503: {
            "model": HealthError,
            "description": "Koneksi database gagal atau slot probe tidak tersedia",
        },
    },
)
async def health(request: Request):
    """Probe koneksi database, bukan jaminan kesiapan seluruh layanan."""
    probe: _HealthProbe = request.state.health_probe
    if (error_type := await probe.check()) is not None:
        request.state.request_error_type = error_type
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Database tidak dapat dihubungi",
                },
            },
        )
    return {"status": "ok"}

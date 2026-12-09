import logging
from contextlib import asynccontextmanager
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ExceptionHandler, Receive, Scope, Send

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
from app.routes import auth, cameras, occupancy, violations, zones
from app.services.camera_event_stream import CameraEventStream

settings.validate_auth()
_ = settings.violations_night_shift  # Parse once at API setup, before serving requests.

logging.basicConfig(format="%(message)s")
for logger in (
    logging.getLogger("uvicorn.error"),
    logging.getLogger("psycopg"),
    logging.getLogger("app.services.camera_event_stream"),
    cast(logging.Logger, engine.pool.logger),
):
    logger.addFilter(redact_exception_details)


@asynccontextmanager
async def _lifespan(_: FastAPI):
    # Created eagerly but started lazily: no LISTEN session or task runs until
    # the first stream subscribes.
    stream = CameraEventStream(engine)
    try:
        yield {"c6_stream": stream}
    finally:
        await stream.aclose()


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
                "application/json": {"schema": {"$ref": "#/components/schemas/HTTPValidationError"}}
            },
        }
        component = "AppRequestValidationError"
        needs_validation_schema = False
        for path_item in paths.values():
            for method, operation in path_item.items():
                if method not in {"get", "put", "post", "delete", "options", "head", "patch", "trace"}:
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
                        "application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}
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

for router in (auth.router, zones.router, cameras.router, occupancy.router, violations.router):
    app.include_router(router, prefix="/api/v1")


def _db_ping() -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")


@app.get("/health")
def health(request: Request):
    try:
        _db_ping()
    except SQLAlchemyError as exc:
        request.state.request_error_type = type(exc).__name__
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

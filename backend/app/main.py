from typing import cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ExceptionHandler

from app.config import settings
from app.core.errors import (
    AppError,
    app_error_handler,
    http_exception_handler,
    unhandled_handler,
    validation_handler,
)
from app.database import engine
from app.routes import cameras, zones

app = FastAPI(title=settings.PROJECT_NAME)

for exc_class, handler in (
    (AppError, app_error_handler),
    (RequestValidationError, validation_handler),
    (StarletteHTTPException, http_exception_handler),
    (Exception, unhandled_handler),
):
    app.add_exception_handler(exc_class, cast(ExceptionHandler, handler))

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (zones.router, cameras.router):
    app.include_router(router, prefix="/api/v1")


def _db_ping() -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")


@app.get("/health")
def health():
    try:
        _db_ping()
    except OperationalError:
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

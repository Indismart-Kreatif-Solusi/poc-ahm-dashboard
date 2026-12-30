from collections.abc import Mapping

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException as StarletteHTTPException

_constraint_messages: dict[str, str] = {}
BEARER_CHALLENGE = {"WWW-Authenticate": "Bearer"}


def register_constraint_messages(messages: dict[str, str]) -> None:
    """Komponen mendaftarkan pesan untuk constraint miliknya sendiri."""
    _constraint_messages.update(messages)


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers: Mapping[str, str] | None = None


def error_json(
    status_code: int,
    code: str,
    message: str,
    details: list[dict] | None = None,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    error: dict = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse(
        status_code=status_code, content={"success": False, "error": error}, headers=headers
    )


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return error_json(exc.status_code, exc.code, exc.message, exc.details, headers=exc.headers)


async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for item in exc.errors():
        if item.get("type") == "json_invalid":
            field = "request"
        else:
            loc = [
                str(part)
                for part in item.get("loc", [])
                if part not in ("body", "query", "path")
            ]
            field = ".".join(loc) or "request"
        details.append(
            {
                "field": field,
                "message": item.get("msg", "input tidak valid"),
            }
        )
    return error_json(400, "VALIDATION_ERROR", "Input tidak valid", details)


HTTP_ERROR_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    500: "INTERNAL_ERROR",
}


async def http_exception_handler(
    _: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    return error_json(exc.status_code, code, str(exc.detail), headers=exc.headers)


async def unhandled_handler(_: Request, _exc: Exception) -> JSONResponse:
    return error_json(500, "INTERNAL_ERROR", "Terjadi kesalahan server")


def _sqlstate(exc: IntegrityError) -> str | None:
    value = getattr(exc.orig, "sqlstate", None)
    return value if isinstance(value, str) else None


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    value = getattr(diag, "constraint_name", None)
    return value if isinstance(value, str) else None


async def integrity_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """Jaring pengaman untuk race antara pre-check aplikasi dan constraint DB."""
    sqlstate = _sqlstate(exc)
    if sqlstate == "23505":  # unique_violation
        name = _constraint_name(exc)
        message = _constraint_messages.get(name) if name else None
        return error_json(409, "CONFLICT", message or "Data sudah ada")
    if sqlstate == "23503":  # foreign_key_violation
        return error_json(
            409, "CONFLICT", "Data terkait masih dipakai atau tidak ditemukan"
        )
    if sqlstate == "23514":  # check_violation
        return error_json(400, "VALIDATION_ERROR", "Input tidak valid")
    request.state.request_error_type = type(exc).__name__
    return error_json(500, "INTERNAL_ERROR", "Terjadi kesalahan server")


async def stale_data_handler(_: Request, exc: StaleDataError) -> JSONResponse:
    """UPDATE kehilangan baris karena request lain menghapusnya."""
    return error_json(404, "NOT_FOUND", "Data tidak ditemukan")

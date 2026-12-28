from fastapi import APIRouter, Request, Response

from app.core import ratelimit
from app.core.envelope import ok
from app.core.errors import AppError
from app.core.username import username_key
from app.deps import CurrentUser, DbSession
from app.schemas.auth import (
    LoginData,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenPair,
    UserProfile,
)
from app.schemas.responses import ErrorResponse, SuccessResponse
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[LoginData], "description": "Pasangan token dan profil user"},
        401: {"model": ErrorResponse, "description": "`INVALID_CREDENTIALS`: kredensial ditolak"},
        423: {"model": ErrorResponse, "description": "`ACCOUNT_LOCKED`: batas percobaan login tercapai"},
        503: {"model": ErrorResponse, "description": "`SERVICE_UNAVAILABLE`: limiter login sedang penuh"},
    },
)
def login(body: LoginRequest, request: Request, session: DbSession) -> dict:
    client = request.client.host if request.client else "unknown"
    account_key = f"account:{client}:{username_key(body.username)}"
    ip_key = f"ip:{client}"
    reserved = ratelimit.check_and_record(ip_key, account_key)
    try:
        result = service.login(session, body.username, body.password)
    except AppError as exc:
        if exc.code == "INVALID_CREDENTIALS":
            ratelimit.record_failure(account_key, reserved)
        else:
            ratelimit.release(account_key, reserved)
            ratelimit.release(ip_key, reserved)
        raise
    except Exception:
        ratelimit.release(account_key, reserved)
        raise
    ratelimit.clear_account(account_key, reserved)
    ratelimit.release(ip_key, reserved)
    return ok(result)


@router.post(
    "/refresh",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[TokenPair], "description": "Pasangan token baru"},
        401: {
            "model": ErrorResponse,
            "description": "`TOKEN_EXPIRED`: JWT kedaluwarsa; `UNAUTHORIZED`: token atau sesi ditolak.",
        },
        503: {
            "model": ErrorResponse,
            "description": "`SERVICE_UNAVAILABLE`: lock sesi sibuk; penolakan ini tidak mencabut sesi.",
        },
    },
)
def refresh(body: RefreshRequest, session: DbSession) -> dict:
    """Rotasi refresh token. Jangan refresh paralel atau kirim ulang token lama
    bila hasil refresh sebelumnya tidak diketahui.
    """
    return ok(service.refresh_access(session, body.refresh_token))


@router.post(
    "/logout",
    status_code=204,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "`TOKEN_EXPIRED`: bearer kedaluwarsa; `UNAUTHORIZED`: bearer, token, atau sesi ditolak.",
        },
        503: {
            "model": ErrorResponse,
            "description": "`SERVICE_UNAVAILABLE`: lock sesi sibuk; penolakan ini tidak mencabut sesi.",
        },
    },
)
def logout(
    body: LogoutRequest, request: Request, session: DbSession, user: CurrentUser
) -> Response:
    """Akhiri sesi dengan access bearer yang valid dan refresh token yang tercatat
    pada sesi yang sama. Respons sukses tidak memiliki body.
    """
    service.logout(session, body.refresh_token, request.state.access_payload)
    return Response(status_code=204)


@router.get(
    "/me",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[UserProfile], "description": "Profil user yang sedang masuk"},
        401: {
            "model": ErrorResponse,
            "description": "`TOKEN_EXPIRED`: bearer kedaluwarsa; `UNAUTHORIZED`: bearer atau sesi ditolak.",
        },
    },
)
def me(user: CurrentUser) -> dict:
    return ok(service.user_me(user))
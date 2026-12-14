from fastapi import APIRouter, Request, Response

from app.core import ratelimit
from app.core.envelope import ok
from app.core.errors import AppError
from app.core.username import username_key
from app.deps import CurrentUser, DbSession
from app.schemas.auth import LoginRequest, LogoutRequest, RefreshRequest
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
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


@router.post("/refresh")
def refresh(body: RefreshRequest, session: DbSession) -> dict:
    return ok(service.refresh_access(session, body.refresh_token))


@router.post("/logout", status_code=204)
def logout(
    body: LogoutRequest, request: Request, session: DbSession, user: CurrentUser
) -> Response:
    service.logout(session, body.refresh_token, request.state.access_payload)
    return Response(status_code=204)


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return ok(service.user_me(user))
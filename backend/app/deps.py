import uuid
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import BEARER_CHALLENGE, AppError
from app.core.security import decode_token
from app.core.time import now_utc
from app.database import get_session
from app.models import AuthSession, User

DbSession = Annotated[Session, Depends(get_session)]

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: DbSession,
) -> User:
    try:
        payload = getattr(request.state, "access_payload", None)
        if payload is None:
            if credentials is None:
                raise AppError(401, "UNAUTHORIZED", "Bearer token wajib dikirim")
            payload = decode_token(credentials.credentials, "access")
            request.state.access_payload = payload
        return validate_access_payload(session, payload)
    except AppError as exc:
        if exc.status_code == 401:
            exc.headers = BEARER_CHALLENGE
        raise


def validate_access_payload(session: Session, payload: dict) -> User:
    try:
        user_id = int(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AppError(401, "UNAUTHORIZED", "Token tidak valid") from exc
    auth_session, user = session.execute(
        select(AuthSession, User)
        .outerjoin(User, col(AuthSession.user_id) == col(User.id))
        .where(col(AuthSession.id) == session_id)
        .execution_options(populate_existing=True)
    ).one_or_none() or (None, None)
    if (
        auth_session is None
        or auth_session.user_id != user_id
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now_utc()
    ):
        raise AppError(401, "UNAUTHORIZED", "Sesi tidak berlaku")
    if user is None or not user.is_active:
        raise AppError(401, "UNAUTHORIZED", "User tidak aktif")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise AppError(403, "FORBIDDEN", "Hanya admin yang boleh melakukan aksi ini")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
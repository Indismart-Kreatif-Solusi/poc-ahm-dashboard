"""Login, refresh, logout, dan profil user."""

import uuid
from datetime import timedelta
from functools import lru_cache

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    initials,
    verify_password,
)
from app.core.time import iso_wib, now_utc
from app.core.username import username_key, username_key_sql
from app.models import AuthSession, RefreshToken, User


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("dummy")


def _find_user(session: Session, username: str) -> User | None:
    stmt = select(User).where(username_key_sql(col(User.username)) == username_key(username.strip()))
    return session.execute(stmt).scalars().first()


def user_me(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "initials": initials(user.full_name),
        "role": user.role,
        "avatar_url": user.avatar_url,
        "role_label": user.role.title(),
        "position": user.position,
        "shift": user.shift,
        "last_login_at": iso_wib(user.last_login_at),
    }


def login(session: Session, username: str, password: str) -> dict:
    user = _find_user(session, username)
    if user is None or not user.is_active:
        verify_password(password, _dummy_hash())  # samakan timing anti-enumerasi
        raise AppError(401, "INVALID_CREDENTIALS", "Username atau password salah")
    user_id = user.id
    assert user_id is not None
    password_hash = user.password_hash
    auth_generation = user.auth_generation
    if not verify_password(password, password_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "Username atau password salah")

    # Serialize session issuance with account changes, not password verification.
    user = session.get(
        User, user_id, with_for_update={"key_share": True}, populate_existing=True
    )
    if (
        user is None
        or not user.is_active
        or user.password_hash != password_hash
        or user.auth_generation != auth_generation
    ):
        raise AppError(401, "INVALID_CREDENTIALS", "Username atau password salah")

    now = now_utc()
    deadline = now + timedelta(hours=8)
    auth_session = AuthSession(
        user_id=user_id,
        auth_generation=auth_generation,
        created_at=now,
        expires_at=deadline,
    )
    session_id = auth_session.id
    refresh, jti, expires_at = create_refresh_token(user_id, session_id, deadline)
    user.last_login_at = now
    session.add(auth_session)
    session.flush()
    session.add(
        RefreshToken(
            user_id=user_id,
            session_id=session_id,
            jti=uuid.UUID(jti),
            expires_at=expires_at,
        )
    )
    session.add(user)
    session.commit()
    access, access_expires_in = create_access_token(user_id, session_id, deadline)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "Bearer",
        "expires_in": access_expires_in,
        "user": user_me(user),
    }


def _lock_session(
    session: Session, session_id: uuid.UUID, user_id: int
) -> AuthSession | None:
    prior_timeout_ms = session.execute(
        text(
            "SELECT setting::integer FROM pg_catalog.pg_settings "
            "WHERE name = 'lock_timeout'"
        )
    ).scalar_one()
    capped = prior_timeout_ms == 0 or prior_timeout_ms > 1000
    if capped:
        session.execute(text("SET LOCAL lock_timeout = '1s'"))

    stmt = (
        select(AuthSession)
        .where(col(AuthSession.id) == session_id, col(AuthSession.user_id) == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    try:
        auth_session = session.execute(stmt).scalars().first()
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) != "55P03":
            raise
        raise AppError(503, "SERVICE_UNAVAILABLE", "Sesi sedang diproses. Coba lagi.") from exc

    # Restore only after success; the request rolls back an aborted transaction.
    if capped:
        session.execute(
            text("SELECT pg_catalog.set_config('lock_timeout', :prior, true)"),
            {"prior": f"{prior_timeout_ms}ms"},
        )
    return auth_session


def _refresh_row(
    session: Session, jti: uuid.UUID, user_id: int, session_id: uuid.UUID
) -> RefreshToken | None:
    return (
        session.execute(
            select(RefreshToken)
            .where(
                col(RefreshToken.jti) == jti,
                col(RefreshToken.user_id) == user_id,
                col(RefreshToken.session_id) == session_id,
            )
            .execution_options(populate_existing=True)
        )
        .scalars()
        .first()
    )


def refresh_access(session: Session, refresh_token: str) -> dict:
    payload = decode_token(refresh_token, "refresh")
    try:
        jti = uuid.UUID(payload["jti"])
        session_id = uuid.UUID(payload["sid"])
        user_id = int(payload["sub"])
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AppError(401, "UNAUTHORIZED", "Refresh token tidak valid") from exc

    auth_session = _lock_session(session, session_id, user_id)
    now = now_utc()
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise AppError(401, "UNAUTHORIZED", "Sesi tidak berlaku")
    # A concurrent account change invalidates this family; do not lock the user here.
    user = session.get(User, user_id, populate_existing=True)
    if user is None or not user.is_active:
        raise AppError(401, "UNAUTHORIZED", "User tidak aktif")
    if auth_session.auth_generation != user.auth_generation:
        raise AppError(401, "UNAUTHORIZED", "Sesi tidak berlaku")
    row = _refresh_row(session, jti, user_id, session_id)
    if row is None or row.expires_at <= now:
        raise AppError(401, "UNAUTHORIZED", "Refresh token sudah tidak berlaku")
    if row.revoked_at is not None:
        if row.replaced_by_jti is not None:
            auth_session.revoked_at = now
            session.commit()
        raise AppError(401, "UNAUTHORIZED", "Refresh token sudah tidak berlaku")
    if auth_session.expires_at - now_utc() < timedelta(seconds=1):
        raise AppError(401, "UNAUTHORIZED", "Sesi tidak berlaku")

    new_token, new_jti, expires_at = create_refresh_token(
        user_id, session_id, auth_session.expires_at
    )
    row.revoked_at = now
    row.replaced_by_jti = uuid.UUID(new_jti)
    session.add(
        RefreshToken(
            user_id=user_id,
            session_id=session_id,
            jti=uuid.UUID(new_jti),
            expires_at=expires_at,
        )
    )
    session.commit()
    access, access_expires_in = create_access_token(
        user_id, session_id, auth_session.expires_at
    )
    if access_expires_in <= 0:
        raise AppError(401, "UNAUTHORIZED", "Sesi tidak berlaku")
    return {
        "access_token": access,
        "refresh_token": new_token,
        "token_type": "Bearer",
        "expires_in": access_expires_in,
    }


def logout(session: Session, refresh_token: str, access_payload: dict) -> None:
    try:
        payload = decode_token(refresh_token, "refresh", allow_expired=True)
        jti = uuid.UUID(payload["jti"])
        session_id = uuid.UUID(payload["sid"])
        user_id = int(payload["sub"])
        if session_id != uuid.UUID(access_payload["sid"]) or user_id != int(
            access_payload["sub"]
        ):
            raise ValueError("session mismatch")
    except (AppError, AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AppError(401, "UNAUTHORIZED", "Logout tidak valid") from exc

    auth_session = _lock_session(session, session_id, user_id)
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now_utc()
    ):
        raise AppError(401, "UNAUTHORIZED", "Logout tidak valid")
    if _refresh_row(session, jti, user_id, session_id) is None:
        raise AppError(401, "UNAUTHORIZED", "Logout tidak valid")
    auth_session.revoked_at = now_utc()
    session.commit()

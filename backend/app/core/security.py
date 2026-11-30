"""Password hashing dan JWT access/refresh token."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import jwt

from app.config import settings
from app.core.errors import AppError

PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    if password.endswith("\0"):
        return False
    try:
        algorithm, iterations, salt, expected = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        ).hex()
        return secrets.compare_digest(actual, expected)
    except (TypeError, ValueError, OverflowError):
        return False


def _encode(payload: dict) -> str:
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_access_token(
    user_id: int, session_id: uuid.UUID, session_expires_at: datetime
) -> tuple[str, int]:
    now = datetime.now(UTC)
    lifetime = cast(int, settings.ACCESS_TOKEN_EXPIRE_SECONDS)  # validated at API startup
    remaining = int((session_expires_at - now).total_seconds())
    expires_in = max(0, min(lifetime, remaining))
    token = _encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
        }
    )
    return token, expires_in


def create_refresh_token(
    user_id: int, session_id: uuid.UUID, session_expires_at: datetime
) -> tuple[str, str, datetime]:
    jti = uuid.uuid4()
    now = datetime.now(UTC)
    token = _encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "type": "refresh",
            "jti": str(jti),
            "iat": now,
            "exp": session_expires_at,
        }
    )
    return token, str(jti), session_expires_at


def decode_token(
    token: str, expected_type: str, *, allow_expired: bool = False
) -> dict:
    options: dict = {"require": ["exp", "iat", "sub"]}
    if allow_expired:
        options["verify_exp"] = False
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            options=cast(Any, options),
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "TOKEN_EXPIRED", "Token kedaluwarsa") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(401, "UNAUTHORIZED", "Token tidak valid") from exc
    if payload.get("type") != expected_type:
        raise AppError(401, "UNAUTHORIZED", "Jenis token tidak sesuai")
    return payload


def initials(full_name: str) -> str:
    words = [word for word in full_name.split() if word]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    if words:
        return words[0][:2].upper()
    return "?"
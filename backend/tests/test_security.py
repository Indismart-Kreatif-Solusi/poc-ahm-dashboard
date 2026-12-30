import base64
import json
import subprocess
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from c6_helpers import alembic_process, disposable_engine, second_database
from sqlalchemy import inspect

from app.config import settings
from app.core.errors import AppError
from app.core.security import (
    PBKDF2_ITERATIONS,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    initials,
    verify_password,
)


def test_password_hash_roundtrip():
    stored = hash_password("rahasia")
    assert stored.startswith(f"pbkdf2_sha256${PBKDF2_ITERATIONS}$")
    assert verify_password("rahasia", stored)
    assert not verify_password("salah", stored)
    assert not verify_password("rahasia", "format-rusak")


def test_password_with_trailing_nul_is_rejected_but_middle_nul_is_valid():
    stored = hash_password("secret")
    assert verify_password("secret", stored)
    assert not verify_password("secret\0", stored)
    middle_nul = hash_password("sec\0ret")
    assert verify_password("sec\0ret", middle_nul)
    assert not verify_password("sec\0ret\0", middle_nul)


def test_access_token_roundtrip():
    session_id = uuid.uuid4()
    token, expires_in = create_access_token(7, session_id, datetime.now(UTC) + timedelta(hours=8))
    payload = decode_token(token, "access")
    assert payload["sub"] == "7"
    assert payload["type"] == "access"
    assert "username" not in payload
    assert "role" not in payload
    assert "jti" not in payload
    assert payload["sid"] == str(session_id)
    assert expires_in == settings.ACCESS_TOKEN_EXPIRE_SECONDS


@pytest.mark.parametrize("duration", [timedelta(hours=8), timedelta(days=8)])
def test_refresh_token_uses_session_deadline(duration):
    session_id = uuid.uuid4()
    deadline = datetime.now(UTC) + duration
    token, jti, expires_at = create_refresh_token(7, session_id, deadline)
    payload = decode_token(token, "refresh")
    assert payload["sub"] == "7"
    assert payload["jti"] == jti
    assert payload["sid"] == str(session_id)
    assert payload["type"] == "refresh"
    assert payload["exp"] == int(deadline.timestamp())
    assert expires_at == deadline


def test_token_type_mismatch_rejected():
    session_id = uuid.uuid4()
    access, _ = create_access_token(7, session_id, datetime.now(UTC) + timedelta(hours=8))
    refresh, _, _ = create_refresh_token(7, session_id, datetime.now(UTC) + timedelta(hours=8))

    with pytest.raises(AppError) as exc:
        decode_token(access, "refresh")
    assert exc.value.code == "UNAUTHORIZED"

    with pytest.raises(AppError) as exc:
        decode_token(refresh, "access")
    assert exc.value.code == "UNAUTHORIZED"


def test_expired_token_reports_token_expired():
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": "7",
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.status_code == 401
    assert exc.value.code == "TOKEN_EXPIRED"


def test_tampered_token_rejected():
    token, _ = create_access_token(7, uuid.uuid4(), datetime.now(UTC) + timedelta(hours=8))
    token += "x"
    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "UNAUTHORIZED"


def test_token_signed_with_other_secret_rejected():
    token = jwt.encode(
        {"sub": "7", "type": "access"},
        "secret-yang-berbeda-" + "x" * 32,
        algorithm=settings.JWT_ALGORITHM,
    )
    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "UNAUTHORIZED"


def _b64url(value: dict) -> str:
    raw = json.dumps(value, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def test_alg_none_token_rejected():
    token = ".".join(
        [_b64url({"alg": "none", "typ": "JWT"}), _b64url({"sub": "7", "type": "access"}), ""]
    )
    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "UNAUTHORIZED"


def test_token_without_exp_rejected():
    token = jwt.encode(
        {"sub": "7", "type": "access", "iat": datetime.now(UTC)},
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.code == "UNAUTHORIZED"


def test_initials():
    assert initials("Rizky Ananda") == "RA"
    assert initials("Rizky") == "RI"
    assert initials("") == "?"


def test_now_utc_is_aware():
    from app.core.time import now_utc
    assert now_utc().tzinfo is not None


def test_auth_session_migration_refuses_unsafe_downgrade(engine):
    with second_database(engine) as url:
        alembic_process(url, "upgrade", "0007")
        with pytest.raises(subprocess.CalledProcessError) as exc:
            alembic_process(url, "downgrade", "0006")
        assert (
            "RuntimeError: Auth session cutover is irreversible: an older backend could "
            "accept revoked tokens. Rollback requires coordinated JWT secret rotation and "
            "session invalidation."
        ) in exc.value.stderr

        other = disposable_engine(url)
        try:
            with other.connect() as connection:
                assert connection.exec_driver_sql(
                    "SELECT version_num FROM alembic_version"
                ).scalar_one() == "0007"
                assert inspect(connection).has_table("auth_sessions")
        finally:
            other.dispose()
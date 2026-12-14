from datetime import UTC, datetime, timedelta
from typing import cast

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlmodel import col
from starlette.types import ExceptionHandler

from app.config import settings
from app.core.errors import AppError, app_error_handler
from app.database import get_session
from app.deps import AdminUser, CurrentUser
from app.models import User
from app.services.auth import login


def _probe_app(session) -> TestClient:
    app = FastAPI()
    app.add_exception_handler(AppError, cast(ExceptionHandler, app_error_handler))

    @app.get("/probe/me")
    def me(user: CurrentUser) -> dict:
        return {"id": user.id, "role": user.role}

    @app.get("/probe/admin")
    def admin(_: AdminUser) -> dict:
        return {"ok": True}

    def override_get_session():
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return TestClient(app, raise_server_exceptions=False)


def test_probe_requires_token(session):
    response = _probe_app(session).get("/probe/me")
    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {"code": "UNAUTHORIZED", "message": "Bearer token wajib dikirim"},
    }
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_viewer_cannot_access_admin_route(user_factory, session):
    viewer = user_factory(role="viewer")
    token = login(session, viewer.username, "secret")["access_token"]
    client = _probe_app(session)

    response = client.get("/probe/admin", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_admin_can_access_admin_route(user_factory, session):
    admin = user_factory(role="admin")
    token = login(session, admin.username, "secret")["access_token"]
    client = _probe_app(session)

    response = client.get("/probe/admin", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


def test_refresh_token_rejected_as_bearer(user_factory, session):
    user = user_factory()
    token = login(session, user.username, "secret")["refresh_token"]
    response = _probe_app(session).get(
        "/probe/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_inactive_user_rejected(user_factory, session):
    user = user_factory()
    token = login(session, user.username, "secret")["access_token"]
    session.execute(
        update(User)
        .where(col(User.id) == user.id)
        .values(is_active=False)
        .execution_options(synchronize_session=False)
    )
    session.commit()

    response = _probe_app(session).get(
        "/probe/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {"code": "UNAUTHORIZED", "message": "User tidak aktif"},
    }
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_expired_access_token_rejected(user_factory, session):
    user = user_factory()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "username": user.username,
            "role": user.role,
            "type": "access",
            "jti": "x",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = _probe_app(session).get(
        "/probe/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_old_access_token_without_session_is_rejected(user_factory, session):
    user = user_factory()
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(user.id), "type": "access", "iat": now, "exp": now + timedelta(minutes=10)},
        settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM,
    )
    assert _probe_app(session).get("/probe/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

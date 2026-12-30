from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from c6_helpers import committed
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import hash_password
from app.core.time import iso_wib
from app.database import get_session
from app.main import app
from app.models import AuthSession, RefreshToken


def _login(client, username, password="secret"):
    return client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


@pytest.fixture
def committed_client(engine, monkeypatch):
    def real_session():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, real_session)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def committed_account(engine):
    ids = []
    password_hash = hash_password("secret")

    def create():
        username = f"account-{uuid4().hex}"
        with committed(engine) as connection:
            user_id = connection.exec_driver_sql(
                "INSERT INTO users (username, password_hash, full_name, position, shift) "
                "VALUES (%s, %s, 'Test User', 'Safety Officer', 'Shift 1') RETURNING id",
                (username, password_hash),
            ).scalar_one()
            connection.commit()
        ids.append(user_id)
        return user_id, username

    yield create

    with committed(engine) as connection:
        for user_id in ids:
            connection.exec_driver_sql("DELETE FROM users WHERE id = %s", (user_id,))
        connection.commit()


def _issued_pair(client, username, password="secret"):
    response = _login(client, username, password)
    assert response.status_code == 200
    return response.json()["data"]


def _session_responses(client, pair):
    access = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {pair['access_token']}"},
    )
    refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
    )
    return access, refresh


@pytest.mark.parametrize("change", ["disable_reenable", "password_hash"])
def test_account_security_change_revokes_existing_sessions(
    committed_client, committed_account, engine, change
):
    user_id, username = committed_account()
    _, other_username = committed_account()
    pairs = [_issued_pair(committed_client, username) for _ in range(2)]
    other_pair = _issued_pair(committed_client, other_username)

    password = "secret"
    with committed(engine) as connection:
        if change == "disable_reenable":
            connection.exec_driver_sql(
                "UPDATE users SET is_active = false WHERE id = %s", (user_id,)
            )
            connection.commit()
            connection.exec_driver_sql(
                "UPDATE users SET is_active = true WHERE id = %s", (user_id,)
            )
        else:
            password = "new-secret"
            connection.exec_driver_sql(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (hash_password(password), user_id),
            )
        connection.commit()

    old_responses = [
        response
        for pair in pairs
        for response in _session_responses(committed_client, pair)
    ]
    new_pair = _issued_pair(committed_client, username, password)
    for valid_pair in (other_pair, new_pair):
        responses = _session_responses(committed_client, valid_pair)
        assert [r.status_code for r in responses] == [200, 200]
    assert [r.status_code for r in old_responses] == [401, 401, 401, 401]
    assert all(r.json()["error"]["code"] == "UNAUTHORIZED" for r in old_responses)


@pytest.mark.parametrize("change", ["profile", "no_op", "rollback"])
def test_ordinary_user_update_preserves_sessions(
    committed_client, committed_account, engine, change
):
    user_id, username = committed_account()
    pair = _issued_pair(committed_client, username)

    with committed(engine) as connection:
        if change == "profile":
            connection.exec_driver_sql(
                "UPDATE users SET full_name = 'Updated name' WHERE id = %s", (user_id,)
            )
        elif change == "no_op":
            connection.exec_driver_sql(
                "UPDATE users SET is_active = is_active, password_hash = password_hash "
                "WHERE id = %s",
                (user_id,),
            )
        else:
            connection.exec_driver_sql(
                "UPDATE users SET is_active = false, password_hash = %s WHERE id = %s",
                (hash_password("rolled-back-password"), user_id),
            )
            connection.rollback()
        if change != "rollback":
            connection.commit()

    responses = _session_responses(committed_client, pair)
    assert [r.status_code for r in responses] == [200, 200]


def test_login_and_me(client, user_factory, session):
    user = user_factory(username="Admin")
    response = _login(client, " admin ")
    assert response.status_code == 200

    data = response.json()["data"]
    assert data["token_type"] == "Bearer"
    assert data["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_SECONDS
    assert data["user"]["id"] == user.id
    assert data["user"]["username"] == "Admin"
    assert data["user"]["initials"] == "UT"
    assert data["user"]["role_label"] == "Admin"
    assert data["user"]["avatar_url"] is None
    assert data["user"]["last_login_at"] is not None

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["data"]["username"] == "Admin"

    session.refresh(user)
    assert iso_wib(user.last_login_at) == data["user"]["last_login_at"]


@pytest.mark.parametrize("engine", ["tr_icu"], indirect=True)
def test_login_ascii_variants_resolve_same_id_in_turkish_locale(client, user_factory, session):
    from app.services.auth import login

    user = user_factory(username="ADMIN")
    for alias in ("Admin", "\t ADMIN \u00a0"):
        response = _login(client, alias)
        assert response.status_code == 200
        data = response.json()["data"]["user"]
        assert (data["id"], data["username"]) == (user.id, "ADMIN")
    data = login(session, "\t Admin \u00a0", "secret")["user"]
    assert (data["id"], data["username"]) == (user.id, "ADMIN")


@pytest.mark.parametrize("engine", ["tr_icu"], indirect=True)
def test_login_keeps_non_ascii_usernames_distinct(client, user_factory):
    upper = user_factory(username="É", password_hash=hash_password("upper-password"))
    try:
        lower = user_factory(username="é", password_hash=hash_password("lower-password"))
    except IntegrityError:
        raise AssertionError("The database rejected a distinct non-ASCII username.") from None
    for user, password, other_password in (
        (upper, "upper-password", "lower-password"),
        (lower, "lower-password", "upper-password"),
    ):
        assert _login(client, user.username, other_password).status_code == 401
        result = _issued_pair(client, user.username, password)
        assert (result["user"]["id"], result["user"]["username"]) == (user.id, user.username)


def test_me_requires_token(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_bad_password(client, user_factory):
    user_factory(username="admin")
    response = _login(client, "admin", password="salah")
    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {
            "code": "INVALID_CREDENTIALS",
            "message": "Username atau password salah",
        },
    }
    assert "WWW-Authenticate" not in response.headers


def test_unknown_user(client):
    response = _login(client, "tidak.ada", password="apapun")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_inactive_user(client, user_factory):
    user_factory(username="admin", is_active=False)
    response = _login(client, "admin")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_refresh_and_logout(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]

    refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert refresh.status_code == 200
    refreshed = refresh.json()["data"]
    assert refreshed["access_token"]
    assert refreshed["refresh_token"]
    assert refreshed["refresh_token"] != login["refresh_token"]
    assert refreshed["token_type"] == "Bearer"

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login["refresh_token"]},
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert logout.status_code == 204

    reused = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "UNAUTHORIZED"


def test_refresh_reuse_revokes_family(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    original = login["refresh_token"]

    first = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert first.status_code == 200

    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "UNAUTHORIZED"

    rotated = first.json()["data"]["refresh_token"]
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": rotated}).status_code
        == 401
    )


def test_refresh_reuse_preserves_other_sessions(client, user_factory):
    user_factory(username="admin")
    first_session = _login(client, "admin").json()["data"]
    second_session = _login(client, "admin").json()["data"]

    rotated = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first_session["refresh_token"]}
    )
    assert rotated.status_code == 200

    reuse = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first_session["refresh_token"]}
    )
    assert reuse.status_code == 401

    other = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second_session["refresh_token"]}
    )
    assert other.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first_session['access_token']}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second_session['access_token']}"}).status_code == 200


def test_logout_revokes_rotated_chain(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    original = login["refresh_token"]

    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original}
    ).json()["data"]

    logout = client.post("/api/v1/auth/logout", json={"refresh_token": original}, headers={"Authorization": f"Bearer {login['access_token']}"})
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {refreshed['access_token']}"}).status_code == 401

    reuse = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refreshed["refresh_token"]}
    )
    assert reuse.status_code == 401


def test_refresh_token_as_bearer_rejected(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login['refresh_token']}"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_access_token_on_refresh_rejected(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["access_token"]}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert "WWW-Authenticate" not in response.headers


def test_logout_with_garbage_refresh_token_is_rejected(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    response = client.post(
        "/api/v1/auth/logout", json={"refresh_token": "bukan-token"},
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert response.status_code == 401


def test_expired_access_token(client, user_factory):
    user = user_factory(username="admin")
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
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_logout_writes_revoked_at(client, user_factory, session):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login["refresh_token"]},
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )

    row = session.execute(select(AuthSession)).scalars().one()
    assert row.revoked_at is not None


def test_retry_after_rotation_revokes_family(client, user_factory, session):
    user = user_factory(username="admin")
    original = _login(client, "admin").json()["data"]["refresh_token"]

    first = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert first.status_code == 200
    retry = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert retry.status_code == 401

    session.expire_all()
    auth_session = session.execute(select(AuthSession).where(AuthSession.user_id == user.id)).scalars().one()
    assert auth_session.revoked_at is not None


def test_rotation_links_chain(client, user_factory, session):
    user = user_factory(username="admin")
    original = _login(client, "admin").json()["data"]["refresh_token"]
    rotated = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original}
    ).json()["data"]["refresh_token"]

    session.expire_all()
    rows = {
        str(row.jti): row
        for row in session.execute(
            select(RefreshToken).where(RefreshToken.user_id == user.id)
        ).scalars()
    }
    original_jti = jwt.decode(
        original, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )["jti"]
    rotated_jti = jwt.decode(
        rotated, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )["jti"]

    assert rows[original_jti].revoked_at is not None
    assert str(rows[original_jti].replaced_by_jti) == rotated_jti
    assert rows[rotated_jti].revoked_at is None


def test_logout_revoked_token_not_replayable(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    client.post("/api/v1/auth/logout", json={"refresh_token": login["refresh_token"]}, headers={"Authorization": f"Bearer {login['access_token']}"})

    replay = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )

    assert replay.status_code == 401


def test_logout_replay_does_not_revoke_other_sessions(client, user_factory):
    user_factory(username="admin")
    first = _login(client, "admin").json()["data"]
    second = _login(client, "admin").json()["data"]

    client.post("/api/v1/auth/logout", json={"refresh_token": first["refresh_token"]}, headers={"Authorization": f"Bearer {first['access_token']}"})
    replay = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    other = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )

    assert replay.status_code == 401
    assert other.status_code == 200


def test_logout_requires_bearer_and_matching_session(client, user_factory):
    user_factory(username="admin")
    first = _login(client, "admin").json()["data"]
    second = _login(client, "admin").json()["data"]
    body = {"refresh_token": first["refresh_token"]}
    assert client.post("/api/v1/auth/logout", json=body).status_code == 401
    assert client.post("/api/v1/auth/logout", json=body, headers={"Authorization": f"Bearer {second['access_token']}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first['access_token']}"}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"}).status_code == 200


def test_expired_ancestor_identifies_session_only_for_logout(client, user_factory):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}).json()["data"]
    payload = jwt.decode(login["refresh_token"], settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    payload["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    expired = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": expired})
    assert refresh.status_code == 401
    assert refresh.json()["error"]["code"] == "TOKEN_EXPIRED"
    assert client.post("/api/v1/auth/logout", json={"refresh_token": expired}, headers={"Authorization": f"Bearer {rotated['access_token']}"}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rotated['access_token']}"}).status_code == 401


def test_session_absolute_expiry_and_missing_state_fail_closed(client, user_factory, session):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    auth_session = session.execute(select(AuthSession)).scalars().one()
    assert timedelta(hours=7, minutes=59) < auth_session.expires_at - auth_session.created_at <= timedelta(hours=8)
    auth_session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401
    auth_session.expires_at = datetime.now(UTC) + timedelta(minutes=5)
    session.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    session.delete(auth_session)
    session.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_rotation_preserves_absolute_deadline(client, user_factory, session):
    user_factory(username="admin")
    login = _login(client, "admin").json()["data"]
    auth_session = session.execute(select(AuthSession)).scalars().one()
    deadline = datetime.now(UTC) + timedelta(minutes=5)
    auth_session.expires_at = deadline
    session.commit()
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert rotated.status_code == 200
    token = rotated.json()["data"]["refresh_token"]
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    assert payload["exp"] <= int(deadline.timestamp())
    access_payload = jwt.decode(rotated.json()["data"]["access_token"], settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    assert access_payload["exp"] <= int(deadline.timestamp())
    assert 0 < rotated.json()["data"]["expires_in"] <= 300
    assert rotated.json()["data"]["expires_in"] <= access_payload["exp"] - access_payload["iat"]
    session.refresh(auth_session)
    assert auth_session.expires_at == deadline


def test_missing_refresh_metadata_fails_closed(client, user_factory, session):
    user_factory(username="admin")
    tokens = _login(client, "admin").json()["data"]
    row = session.execute(select(RefreshToken)).scalars().one()
    session.delete(row)
    session.commit()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}, headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 200


def test_old_refresh_without_session_is_rejected(client, user_factory):
    user = user_factory(username="admin")
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(user.id), "jti": "d4070e37-e5f3-4b29-a2c8-8bef365f4d1a", "type": "refresh", "iat": now, "exp": now + timedelta(minutes=5)},
        settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM,
    )
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": token}).status_code == 401


def test_refresh_with_less_than_one_second_left_does_not_rotate(client, user_factory, session, monkeypatch):
    user_factory(username="admin")
    tokens = _login(client, "admin").json()["data"]
    frozen = datetime.now(UTC)
    auth_session = session.execute(select(AuthSession)).scalars().one()
    auth_session.expires_at = frozen + timedelta(milliseconds=500)
    session.commit()

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr("app.services.auth.now_utc", lambda: frozen)
    monkeypatch.setattr("app.core.security.datetime", FrozenDateTime)
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401
    session.expire_all()
    row = session.execute(select(RefreshToken)).scalars().one()
    assert row.revoked_at is None
    assert row.replaced_by_jti is None
    auth_session = session.execute(select(AuthSession)).scalars().one()
    assert auth_session.revoked_at is None
    auth_session.expires_at = frozen + timedelta(minutes=5)
    session.commit()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 200


@pytest.mark.parametrize("commit_seconds", [2, 3], ids=["subsecond-remains", "deadline-passed"])
def test_refresh_commit_leaves_no_representable_lifetime(client, user_factory, session, monkeypatch, commit_seconds):
    user_factory(username="admin")
    tokens = _login(client, "admin").json()["data"]
    clock = [datetime.now(UTC)]
    auth_session = session.execute(select(AuthSession)).scalars().one()
    auth_session.expires_at = clock[0] + timedelta(milliseconds=2500)
    session.commit()

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0]

    real_commit = session.commit

    def slow_commit():
        real_commit()
        clock[0] += timedelta(seconds=commit_seconds)

    monkeypatch.setattr("app.services.auth.now_utc", lambda: clock[0])
    monkeypatch.setattr("app.core.security.datetime", FrozenDateTime)
    monkeypatch.setattr(session, "commit", slow_commit)
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401
    session.expire_all()
    rows = session.execute(select(RefreshToken)).scalars().all()
    assert len(rows) == 2
    old = next(row for row in rows if row.replaced_by_jti is not None)
    assert old.revoked_at is not None


@pytest.mark.parametrize("operation", ["login", "refresh"])
def test_access_lifetime_starts_after_commit(client, user_factory, session, monkeypatch, operation):
    user_factory(username="admin")
    tokens = _login(client, "admin").json()["data"] if operation == "refresh" else None
    started_at = datetime.now(UTC)
    clock = [started_at]

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0]

    real_commit = session.commit

    def slow_commit():
        real_commit()
        clock[0] += timedelta(seconds=2)

    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_SECONDS", 1)
    monkeypatch.setattr("app.services.auth.now_utc", lambda: clock[0])
    monkeypatch.setattr("app.core.security.datetime", FrozenDateTime)
    monkeypatch.setattr(session, "commit", slow_commit)
    if tokens is None:
        response = _login(client, "admin")
    else:
        response = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 200
    data = response.json()["data"]
    payload = jwt.decode(
        data["access_token"], settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM],
        options={"verify_iat": False, "verify_exp": False},
    )
    assert payload["iat"] == int(started_at.timestamp()) + 2
    assert payload["exp"] == payload["iat"] + 1
    assert data["expires_in"] == 1
    if operation == "login":
        deadline = started_at + timedelta(hours=8)
        assert session.execute(select(AuthSession)).scalars().one().expires_at == deadline
        assert session.execute(select(RefreshToken)).scalars().one().expires_at == deadline

"""Auth races over independent, committed database connections."""

import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from c6_helpers import committed
from fastapi.testclient import TestClient
from psycopg.errors import LockNotAvailable
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.security import decode_token, hash_password
from app.deps import validate_access_payload
from app.main import app
from app.models import AuthSession, RefreshToken, User
from app.services import auth as auth_service
from app.services.auth import login, logout, refresh_access


def _run_blocked_pair(engine, monkeypatch, first, second):
    original = auth_service._lock_session
    held = threading.Event()
    release = threading.Event()
    waiting = threading.Event()
    guard = threading.Lock()
    calls = 0
    waiter_pid = []

    def controlled_lock(session, session_id, user_id):
        nonlocal calls
        with guard:
            calls += 1
            call = calls
        if call == 1:
            result = original(session, session_id, user_id)
            held.set()
            if not release.wait(15):
                raise TimeoutError("test did not release session lock")
            return result
        if call == 2:
            waiter_pid.append(
                session.execute(select(func.pg_backend_pid())).scalar_one()
            )
            waiting.set()
        return original(session, session_id, user_id)

    monkeypatch.setattr(auth_service, "_lock_session", controlled_lock)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(first)
        try:
            assert held.wait(10), "first operation did not acquire session lock"
            second_future = executor.submit(second)
            assert waiting.wait(10), "second operation did not attempt session lock"
            deadline = time.monotonic() + 10
            with engine.connect() as connection:
                while not connection.execute(
                    select(func.pg_blocking_pids(waiter_pid[0]))
                ).scalar_one():
                    assert time.monotonic() < deadline, (
                        "second operation did not block on the lock"
                    )
                    time.sleep(0.01)
        finally:
            release.set()
        return first_future.result(), second_future.result()


def test_concurrent_refresh_revokes_family(engine, monkeypatch):
    username = f"race-{uuid.uuid4().hex[:8]}"
    with Session(engine) as session:
        user = User(
            username=username,
            password_hash=hash_password("secret"),
            full_name="Race User",
            role="admin",
            position="Safety Officer",
            shift="Shift 2",
            is_active=True,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        tokens = login(session, username, "secret")
        token = tokens["refresh_token"]
        user_id = user.id

    def refresh():
        with Session(engine) as session:
            try:
                return 200, refresh_access(session, token)
            except AppError as exc:
                assert (exc.status_code, exc.code) == (401, "UNAUTHORIZED")
                return exc.status_code, None

    try:
        results = _run_blocked_pair(engine, monkeypatch, refresh, refresh)

        assert sorted(status for status, _ in results) == [200, 401]

        with Session(engine) as session:
            auth_session = (
                session.execute(
                    select(AuthSession).where(col(AuthSession.user_id) == user_id)
                )
                .scalars()
                .one()
            )
            assert auth_session.revoked_at is not None
            winner = next(result for status, result in results if status == 200)
            assert winner is not None
            try:
                refresh_access(session, winner["refresh_token"])
                assert False, "rotated token survived reuse"
            except AppError as exc:
                assert (exc.status_code, exc.code) == (401, "UNAUTHORIZED")
    finally:
        with Session(engine) as session:
            row = session.get(User, user_id)
            if row is not None:
                session.delete(row)
                session.commit()


@pytest.mark.parametrize("logout_first", [False, True])
def test_logout_serializes_with_rotation(engine, monkeypatch, logout_first):
    username = f"logout-race-{uuid.uuid4().hex[:8]}"
    with Session(engine) as session:
        user = User(
            username=username,
            password_hash=hash_password("secret"),
            full_name="Race User",
            role="admin",
            position="Safety Officer",
            shift="Shift 2",
            is_active=True,
        )
        session.add(user)
        session.commit()
        tokens = login(session, username, "secret")
        user_id = user.id

    def rotate():
        with Session(engine) as session:
            try:
                return refresh_access(session, tokens["refresh_token"])
            except AppError as exc:
                assert (exc.status_code, exc.code) == (401, "UNAUTHORIZED")
                return None

    def revoke():
        with Session(engine) as session:
            logout(
                session,
                tokens["refresh_token"],
                decode_token(tokens["access_token"], "access"),
            )

    try:
        if logout_first:
            _, result = _run_blocked_pair(engine, monkeypatch, revoke, rotate)
            assert result is None
        else:
            result, _ = _run_blocked_pair(engine, monkeypatch, rotate, revoke)
            assert result is not None
        with Session(engine) as session:
            auth_session = (
                session.execute(
                    select(AuthSession).where(col(AuthSession.user_id) == user_id)
                )
                .scalars()
                .one()
            )
            assert auth_session.revoked_at is not None
            if result is not None:
                try:
                    refresh_access(session, result["refresh_token"])
                    assert False, "rotation survived logout"
                except AppError as exc:
                    assert (exc.status_code, exc.code) == (401, "UNAUTHORIZED")
    finally:
        with Session(engine) as session:
            row = session.get(User, user_id)
            if row is not None:
                session.delete(row)
                session.commit()


@pytest.fixture
def committed_user(engine):
    with Session(engine, expire_on_commit=False) as session:
        user = User(
            username=f"security-race-{uuid.uuid4().hex}",
            password_hash=hash_password("secret"),
            full_name="Race Test",
            position="Safety Officer",
            shift="Shift 1",
        )
        session.add(user)
        session.commit()
    try:
        yield user
    finally:
        with Session(engine) as session:
            session.execute(delete(User).where(col(User.id) == user.id))
            session.commit()


def _auth_outcome(operation, *args):
    try:
        operation(*args)
    except AppError as exc:
        return exc.status_code, exc.code
    return 200, None


@pytest.mark.parametrize("change", ["password_hash", "disable_reenable"])
def test_login_denies_if_credentials_change_after_verification(
    engine, committed_user, monkeypatch, change
):
    user = committed_user
    verified = threading.Event()
    release = threading.Event()
    original_verify = auth_service.verify_password

    def verify_and_wait(password, password_hash):
        valid = original_verify(password, password_hash)
        if valid:
            verified.set()
            assert release.wait(5), "account update did not release login"
        return valid

    def attempt_login():
        with Session(engine, expire_on_commit=False) as session:
            session.connection().exec_driver_sql("SET LOCAL statement_timeout = '3s'")
            return _auth_outcome(login, session, user.username, "secret")

    monkeypatch.setattr(auth_service, "verify_password", verify_and_wait)
    with ThreadPoolExecutor(max_workers=1) as executor:
        attempt = executor.submit(attempt_login)
        try:
            assert verified.wait(5), "login never verified the original credentials"
            with committed(engine) as connection:
                connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")
                if change == "password_hash":
                    connection.exec_driver_sql(
                        "UPDATE users SET password_hash = %s WHERE id = %s",
                        (hash_password("changed-secret"), user.id),
                    )
                else:
                    connection.exec_driver_sql(
                        "UPDATE users SET is_active = false WHERE id = %s", (user.id,)
                    )
                    connection.exec_driver_sql(
                        "UPDATE users SET is_active = true WHERE id = %s", (user.id,)
                    )
                connection.commit()
        finally:
            release.set()
        outcome = attempt.result(timeout=5)

    with Session(engine) as session:
        counts = tuple(
            session.execute(
                select(func.count()).select_from(model).where(col(model.user_id) == user.id)
            ).scalar_one()
            for model in (AuthSession, RefreshToken)
        )
    assert (outcome, counts) == ((401, "INVALID_CREDENTIALS"), (0, 0))


def test_concurrent_logins_capture_last_login_under_user_lock(
    engine, committed_user, monkeypatch
):
    user = committed_user
    # Anchor JWT expiry near the real clock, but prescribe the samples' order.
    t1 = datetime.now(UTC).replace(microsecond=0)
    t2 = t1 + timedelta(seconds=1)
    held = threading.Event()
    release = threading.Event()
    worker = threading.local()
    first_pid, second_pid = Future[int](), Future[int]()
    original_refresh = auth_service.create_refresh_token

    def capture_time():
        if worker.first:
            return t1
        assert release.is_set(), "second login sampled last_login_at before the user lock cleared"
        return t2

    def pause_first_refresh(*args):
        if worker.first:
            held.set()
            assert release.wait(15), "test did not release the first login"
        return original_refresh(*args)

    def attempt_login(pid: Future[int], *, first: bool):
        worker.first = first
        with engine.connect() as connection:
            connection.exec_driver_sql("SET statement_timeout = '10s'")
            pid.set_result(connection.execute(select(func.pg_backend_pid())).scalar_one())
            connection.commit()
            with Session(connection) as session:
                return login(session, user.username, "secret")

    monkeypatch.setattr(auth_service, "now_utc", capture_time)
    monkeypatch.setattr(auth_service, "create_refresh_token", pause_first_refresh)
    with engine.begin() as observer, ThreadPoolExecutor(max_workers=2) as executor:
        observer.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        first = executor.submit(attempt_login, first_pid, first=True)
        try:
            deadline = time.monotonic() + 5
            while not held.wait(0.01):
                if first.done():
                    first.result(timeout=0)
                    pytest.fail("first login finished without pausing before commit")
                assert time.monotonic() < deadline, "first login did not reach token issuance"

            blocker = first_pid.result(timeout=0)
            second = executor.submit(attempt_login, second_pid, first=False)
            deadline = time.monotonic() + 5
            while True:
                for attempt in (first, second):
                    if attempt.done():
                        attempt.result(timeout=0)
                        pytest.fail("login finished before PostgreSQL confirmed the lock wait")
                if second_pid.done() and blocker in observer.execute(
                    select(func.pg_blocking_pids(second_pid.result(timeout=0)))
                ).scalar_one():
                    break
                assert time.monotonic() < deadline, "second login did not block on the first login"
                time.sleep(0.01)
        finally:
            release.set()
        results = first.result(timeout=10), second.result(timeout=10)

    payloads = [decode_token(result["refresh_token"], "refresh") for result in results]
    assert payloads[0]["sid"] != payloads[1]["sid"]
    assert payloads[0]["jti"] != payloads[1]["jti"]
    with Session(engine) as session:
        session.connection().exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        last_login_at = session.execute(
            select(col(User.last_login_at)).where(col(User.id) == user.id)
        ).scalar_one()
        assert last_login_at == t2
        for payload in payloads:
            sid = uuid.UUID(payload["sid"])
            auth_session = session.get(AuthSession, sid)
            refresh = session.execute(
                select(RefreshToken).where(col(RefreshToken.jti) == uuid.UUID(payload["jti"]))
            ).scalar_one()
            assert auth_session is not None
            assert refresh.session_id == auth_session.id
            assert refresh.user_id == auth_session.user_id == user.id
            assert payload["sub"] == str(user.id)
            assert refresh.expires_at == auth_session.expires_at
            assert payload["exp"] == int(refresh.expires_at.timestamp())


def test_refresh_denies_after_account_change_with_cached_user(engine, committed_user):
    user = committed_user
    with Session(engine) as session:
        tokens = login(session, user.username, "secret")

    with Session(engine) as session:
        cached_user = session.get(User, user.id)
        assert cached_user is not None and cached_user.is_active
        with committed(engine) as connection:
            connection.exec_driver_sql(
                "UPDATE users SET is_active = false WHERE id = %s", (user.id,)
            )
            connection.exec_driver_sql(
                "UPDATE users SET is_active = true WHERE id = %s", (user.id,)
            )
            connection.commit()
        assert _auth_outcome(refresh_access, session, tokens["refresh_token"]) == (
            401, "UNAUTHORIZED"
        )


def test_refresh_admitted_before_account_change_returns_unusable_pair(
    engine, committed_user, monkeypatch
):
    user = committed_user
    with Session(engine) as session:
        tokens = login(session, user.username, "secret")

    admitted = threading.Event()
    release = threading.Event()
    original_create = auth_service.create_refresh_token

    def create_and_wait(*args):
        result = original_create(*args)
        admitted.set()
        assert release.wait(5), "account update did not release refresh"
        return result

    def rotate():
        with Session(engine, expire_on_commit=False) as session:
            session.connection().exec_driver_sql("SET LOCAL statement_timeout = '3s'")
            return refresh_access(session, tokens["refresh_token"])

    with monkeypatch.context() as patch:
        patch.setattr(auth_service, "create_refresh_token", create_and_wait)
        with ThreadPoolExecutor(max_workers=1) as executor:
            attempt = executor.submit(rotate)
            try:
                assert admitted.wait(5), "refresh never reached token rotation"
                with committed(engine) as connection:
                    connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")
                    connection.exec_driver_sql(
                        "UPDATE users SET password_hash = %s WHERE id = %s",
                        (hash_password("changed-secret"), user.id),
                    )
                    connection.commit()
            finally:
                release.set()
            rotated = attempt.result(timeout=5)

    with Session(engine) as session:
        payload = decode_token(rotated["access_token"], "access")
        access = _auth_outcome(validate_access_payload, session, payload)
        refresh = _auth_outcome(refresh_access, session, rotated["refresh_token"])
    assert (access, refresh) == ((401, "UNAUTHORIZED"), (401, "UNAUTHORIZED"))


@pytest.fixture
def committed_auth(engine, committed_user):
    with Session(engine) as session:
        tokens = login(session, committed_user.username, "secret")
    return tokens, decode_token(tokens["refresh_token"], "refresh")


@contextmanager
def _hold_session_row(engine, session_id):
    with committed(engine) as connection:
        connection.execute(
            select(col(AuthSession.id))
            .where(col(AuthSession.id) == session_id)
            .with_for_update()
        ).scalar_one()
        yield


def _auth_state(engine, session_id):
    with Session(engine) as session:
        auth_session = session.get(AuthSession, session_id)
        assert auth_session is not None
        rows = session.execute(
            select(RefreshToken).where(col(RefreshToken.user_id) == auth_session.user_id)
        ).scalars()
        return auth_session.revoked_at, {
            row.jti: (row.revoked_at, row.replaced_by_jti) for row in rows
        }


@pytest.mark.parametrize(
    ("operation", "prior_timeout", "fuse", "expected_timeout_ms"),
    [
        pytest.param("refresh", None, "1500ms", 1000, id="refresh-default"),
        pytest.param("logout", "2s", "1500ms", 1000, id="logout-capped"),
        pytest.param("refresh", "250ms", "750ms", 250, id="refresh-stricter"),
    ],
)
def test_auth_lock_contention(
    engine, committed_auth, operation, prior_timeout, fuse, expected_timeout_ms
):
    tokens, payload = committed_auth
    session_id, jti = uuid.UUID(payload["sid"]), uuid.UUID(payload["jti"])
    path = f"/api/v1/auth/{operation}"
    body = {"refresh_token": tokens["refresh_token"]}
    headers = (
        {"Authorization": f"Bearer {tokens['access_token']}"}
        if operation == "logout"
        else {}
    )
    failed_connection = None
    db_outcome = []
    observed_timeouts = []

    def set_timeouts(connection):
        connection.execute(
            text("SELECT set_config('statement_timeout', :fuse, true)"), {"fuse": fuse}
        )
        if prior_timeout is not None:
            connection.execute(
                text("SELECT set_config('lock_timeout', :prior, true)"),
                {"prior": prior_timeout},
            )

    def observe_lock_timeout(_conn, cursor, statement, *_args):
        if "FROM auth_sessions" in statement and statement.rstrip().endswith("FOR UPDATE"):
            with cursor.connection.cursor() as observer:
                observer.execute(
                    "SELECT setting::int FROM pg_catalog.pg_settings "
                    "WHERE name = 'lock_timeout'"
                )
                row = observer.fetchone()
                assert row is not None
                observed_timeouts.append(row[0])

    def record_error(context):
        nonlocal failed_connection
        failed_connection = context.connection
        db_outcome.append(getattr(context.original_exception, "sqlstate", None))

    def record_rollback(connection):
        if connection is failed_connection:
            db_outcome.append("rollback")

    listeners = (
        ("begin", set_timeouts),
        ("before_cursor_execute", observe_lock_timeout),
        ("handle_error", record_error),
        ("rollback", record_rollback),
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        with _hold_session_row(engine, session_id):
            for name, listener in listeners:
                event.listen(engine, name, listener)
            try:
                response = client.post(path, json=body, headers=headers)
            finally:
                for name, listener in listeners:
                    event.remove(engine, name, listener)

            assert response.status_code == 503, db_outcome
            assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert db_outcome == ["55P03", "rollback"]
            assert observed_timeouts == [expected_timeout_ms]
            assert _auth_state(engine, session_id) == (None, {jti: (None, None)})

        response = client.post(path, json=body, headers=headers)

    if operation == "logout":
        assert response.status_code == 204
        revoked, rows = _auth_state(engine, session_id)
        assert revoked is not None
        assert rows == {jti: (None, None)}
    else:
        assert response.status_code == 200
        new_token = response.json()["data"]["refresh_token"]
        new_jti = uuid.UUID(decode_token(new_token, "refresh")["jti"])
        assert new_jti != jti
        revoked, rows = _auth_state(engine, session_id)
        assert revoked is None
        assert rows.keys() == {jti, new_jti}
        assert rows[jti][0] is not None
        assert rows[jti][1] == new_jti
        assert rows[new_jti] == (None, None)


@pytest.mark.parametrize(("prior_timeout", "found"), [("0", True), ("2s", False)])
def test_auth_lock_restores_timeout_after_select(engine, committed_auth, prior_timeout, found):
    _, payload = committed_auth
    session_id = uuid.UUID(payload["sid"]) if found else uuid.uuid4()
    with committed(engine) as connection, Session(connection) as session:
        if prior_timeout != "0":
            session.execute(
                text("SELECT set_config('lock_timeout', :prior, true)"),
                {"prior": prior_timeout},
            )
        result = auth_service._lock_session(session, session_id, int(payload["sub"]))
        assert (result is not None) == found
        assert session.execute(text("SHOW lock_timeout")).scalar_one() == prior_timeout
        session.commit()
        assert session.execute(text("SHOW lock_timeout")).scalar_one() == "0"


def test_auth_lock_propagates_statement_timeout(engine, committed_auth):
    _, payload = committed_auth
    session_id = uuid.UUID(payload["sid"])
    with (
        _hold_session_row(engine, session_id),
        committed(engine) as connection,
        Session(connection) as session,
    ):
        session.execute(text("SET LOCAL statement_timeout = '250ms'"))
        with pytest.raises(DBAPIError) as caught:
            auth_service._lock_session(session, session_id, int(payload["sub"]))
        assert getattr(caught.value.orig, "sqlstate", None) == "57014"
        statement = caught.value.statement
        assert statement is not None
        assert "FROM auth_sessions" in statement
        assert statement.rstrip().endswith("FOR UPDATE")
        session.rollback()
        assert session.execute(text("SHOW lock_timeout")).scalar_one() == "0"


@pytest.mark.parametrize(
    "guc_prefix",
    [
        pytest.param("SET LOCAL lock_timeout", id="setup"),
        pytest.param("SELECT pg_catalog.set_config('lock_timeout',", id="restore"),
    ],
)
def test_auth_lock_propagates_guc_lock_error(engine, committed_auth, guc_prefix):
    _, payload = committed_auth
    original = LockNotAvailable()
    injected = None

    def fail_guc(_conn, _cursor, statement, parameters, *_args):
        nonlocal injected
        if statement.startswith(guc_prefix):
            injected = OperationalError(statement, parameters, original)
            raise injected

    with committed(engine) as connection, Session(connection) as session:
        event.listen(connection, "before_cursor_execute", fail_guc)
        try:
            with pytest.raises(OperationalError) as caught:
                auth_service._lock_session(
                    session, uuid.UUID(payload["sid"]), int(payload["sub"])
                )
        finally:
            event.remove(connection, "before_cursor_execute", fail_guc)

        assert caught.value is injected
        assert caught.value.orig is original
        assert original.sqlstate == "55P03"

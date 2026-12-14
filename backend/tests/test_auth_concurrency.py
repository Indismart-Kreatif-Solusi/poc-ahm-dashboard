"""Strict rotation serializes competing refreshes and revokes the family on reuse."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.errors import AppError
from app.core.security import decode_token, hash_password
from app.models import AuthSession, User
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
            except AppError:
                return 401, None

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
                assert exc.status_code == 401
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
            except AppError:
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
                    assert exc.status_code == 401
    finally:
        with Session(engine) as session:
            row = session.get(User, user_id)
            if row is not None:
                session.delete(row)
                session.commit()

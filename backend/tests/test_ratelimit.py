import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace

import httpx
import pytest

from app.core import middleware, ratelimit
from app.core.errors import AppError
from app.core.security import hash_password
from app.services import auth as auth_service


def _login(client, password: str = "secret", username: str = "admin"):
    return client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )


def test_login_lockout_after_repeated_failures(client, user_factory, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    user_factory(username="admin")

    assert _login(client, "salah").status_code == 401
    assert _login(client, "salah").status_code == 401

    response = _login(client)
    assert response.status_code == 423
    assert response.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_timed_out_login_does_not_consume_rate_limit(client, user_factory, monkeypatch):
    monkeypatch.setattr(middleware, "_BODY_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 2)
    user_factory(username="admin")

    async def check_login_quota():
        async def incomplete_login():
            yield b'{"username":"admin","password":"wrong"'
            await asyncio.sleep(0.15)
            yield b"}"

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=client.app), base_url="http://test"
        ) as asgi_client:
            assert (await _login(asgi_client, "wrong")).status_code == 401
            async with asyncio.timeout(1):
                response = await asgi_client.post(
                    "/api/v1/auth/login",
                    content=incomplete_login(),
                    headers={"Content-Type": "application/json"},
                )
            assert response.status_code == 408
            assert response.json()["error"]["code"] == "REQUEST_TIMEOUT"
            assert (await _login(asgi_client, "wrong")).status_code == 401
            assert (await _login(asgi_client)).status_code == 423

    asyncio.run(check_login_quota())


def test_successful_login_clears_failures(client, user_factory, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    user_factory(username="admin")

    assert _login(client, "salah").status_code == 401
    assert _login(client).status_code == 200
    assert _login(client, "salah").status_code == 401
    assert _login(client).status_code == 200


def test_star_username_success_does_not_leave_a_pending_attempt(
    client, user_factory, monkeypatch
):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 1)
    user_factory(username="*")
    assert _login(client, username="*").status_code == 200
    assert _login(client, username="*").status_code == 200


def test_star_username_failures_reset_without_clearing_ip_policy(
    client, user_factory, monkeypatch
):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 4)
    user_factory(username="*")
    for _ in range(3):
        assert _login(client, "wrong", username="*").status_code == 401
        assert _login(client, username="*").status_code == 200


def test_login_lockout_is_shared_across_usernames_per_ip(
    client, user_factory, monkeypatch
):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 10)
    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 2)
    for name in ("satu", "dua", "tiga"):
        user_factory(username=name)

    assert _login(client, "salah", username="satu").status_code == 401
    assert _login(client, "salah", username="dua").status_code == 401
    assert _login(client, "secret", username="tiga").status_code == 423


@pytest.mark.parametrize(
    "error", [AppError(503, "UNAVAILABLE", "unavailable"), RuntimeError("db unavailable")]
)
def test_infrastructure_errors_do_not_erase_or_consume_account_failures(
    client_factory, user_factory, monkeypatch, error
):
    client = client_factory(raise_server_exceptions=False)
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    user_factory(username="admin")
    assert _login(client, "wrong").status_code == 401

    original_login = auth_service.login

    def unavailable(*args):
        raise error

    monkeypatch.setattr(auth_service, "login", unavailable)
    assert _login(client).status_code in (500, 503)
    monkeypatch.setattr(auth_service, "login", original_login)

    assert _login(client, "wrong").status_code == 401
    assert _login(client).status_code == 423


def test_success_preserves_later_concurrent_failures(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 4)
    started, finish = Event(), Event()

    def login(_session, _username, password):
        if password == "slow-success":
            started.set()
            assert finish.wait(5)
            return {}
        raise AppError(401, "INVALID_CREDENTIALS", "invalid")

    monkeypatch.setattr(auth_service, "login", login)
    assert _login(client, "wrong").status_code == 401
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(_login, client, "slow-success")
        try:
            assert started.wait(5)
            assert _login(client, "wrong").status_code == 401
            assert _login(client, "wrong").status_code == 401
        finally:
            finish.set()
        assert pending.result(timeout=5).status_code == 200

    assert _login(client, "wrong").status_code == 401
    assert _login(client, "wrong").status_code == 401
    assert _login(client, "wrong").status_code == 423


def test_login_rejects_nul_in_username_and_trailing_nul_in_password(client, user_factory):
    user_factory(username="admin")
    response = _login(client, username="ad\x00min")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    response = _login(client, password="secret\x00")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_accepts_valid_password_with_internal_nul(client, user_factory):
    password = "sec\x00ret"
    user_factory(username="admin", password_hash=hash_password(password))
    assert _login(client, password=password).status_code == 200


def test_later_infrastructure_failure_preserves_concurrent_credential_failure(
    client_factory, monkeypatch
):
    client = client_factory(raise_server_exceptions=False)
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    started, finish = Event(), Event()

    def login(_session, _username, password):
        if password == "unavailable":
            started.set()
            assert finish.wait(5)
            raise RuntimeError("db unavailable")
        raise AppError(401, "INVALID_CREDENTIALS", "invalid")

    monkeypatch.setattr(auth_service, "login", login)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(_login, client, "unavailable")
        try:
            assert started.wait(5)
            assert _login(client, "wrong").status_code == 401
        finally:
            finish.set()
        assert pending.result(timeout=5).status_code == 500

    assert _login(client, "wrong").status_code == 401
    assert _login(client, "wrong").status_code == 423


def test_failure_completed_after_success_started_is_not_cleared(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    failure_started, finish_failure = Event(), Event()
    success_started, finish_success = Event(), Event()

    def login(_session, _username, password):
        if password == "slow-failure":
            failure_started.set()
            assert finish_failure.wait(5)
            raise AppError(401, "INVALID_CREDENTIALS", "invalid")
        if password == "slow-success":
            success_started.set()
            assert finish_success.wait(5)
            return {}
        raise AppError(401, "INVALID_CREDENTIALS", "invalid")

    monkeypatch.setattr(auth_service, "login", login)
    with ThreadPoolExecutor(max_workers=2) as pool:
        failure = pool.submit(_login, client, "slow-failure")
        try:
            assert failure_started.wait(5)
            success = pool.submit(_login, client, "slow-success")
            assert success_started.wait(5)
            finish_failure.set()
            assert failure.result(timeout=5).status_code == 401
        finally:
            finish_failure.set()
            finish_success.set()
        assert success.result(timeout=5).status_code == 200

    assert _login(client, "wrong").status_code == 401
    assert _login(client, "wrong").status_code == 423


def test_unexpected_error_still_consumes_ip_quota(client_factory, monkeypatch):
    client = client_factory(raise_server_exceptions=False)
    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 1)

    def unavailable(*args):
        raise RuntimeError("db unavailable")

    monkeypatch.setattr(auth_service, "login", unavailable)
    assert _login(client, username="*").status_code == 500
    assert _login(client, username="another").status_code == 423


@pytest.fixture
def limiter_clock(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(ratelimit, "time", SimpleNamespace(monotonic=lambda: clock.now))
    return clock


def _assert_admission_denied(ip_key, account_key, status_code, code):
    with pytest.raises(AppError) as exc:
        ratelimit.check_and_record(ip_key, account_key)
    assert (exc.value.status_code, exc.value.code) == (status_code, code)


def test_limiter_reserves_only_when_all_required_slots_fit(limiter_clock, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 3)
    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 3)

    ratelimit.check_and_record("ip:a", "account:a:admin")
    _assert_admission_denied("ip:b", "account:b:admin", 503, "SERVICE_UNAVAILABLE")
    ratelimit.check_and_record("ip:a", "account:a:second")
    _assert_admission_denied("ip:a", "account:a:third", 503, "SERVICE_UNAVAILABLE")
    ratelimit.check_and_record("ip:a", "account:a:admin")
    _assert_admission_denied("ip:a", "account:a:third", 423, "ACCOUNT_LOCKED")


def test_limiter_admits_only_one_request_for_last_slot(limiter_clock, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 3)
    ratelimit.check_and_record("ip:a", "account:a:admin")
    ready = Barrier(2, timeout=5)

    def admit(account_key):
        ready.wait()
        try:
            ratelimit.check_and_record("ip:a", account_key)
        except AppError as exc:
            assert exc.status_code == 503
            return exc.code
        return "admitted"

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(admit, "account:a:first")
        second = pool.submit(admit, "account:a:second")
        assert {first.result(timeout=5), second.result(timeout=5)} == {
            "admitted",
            "SERVICE_UNAVAILABLE",
        }


def test_limiter_reclaims_expired_keys_but_keeps_staggered_pending_attempts(
    limiter_clock, monkeypatch
):
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 4)
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    ratelimit.check_and_record("ip:old", "account:old:admin")
    ip_key, account_key = "ip:keep", "account:keep:admin"
    ratelimit.check_and_record(ip_key, account_key)
    limiter_clock.now = 1.0
    ratelimit.check_and_record(ip_key, account_key)

    limiter_clock.now = 59.999
    _assert_admission_denied("ip:new", "account:new:admin", 503, "SERVICE_UNAVAILABLE")
    limiter_clock.now = 60.0
    ratelimit.check_and_record("ip:new", "account:new:admin")

    succeeded = ratelimit.check_and_record(ip_key, account_key)
    ratelimit.clear_account(account_key, succeeded)
    ratelimit.release(ip_key, succeeded)
    ratelimit.check_and_record(ip_key, account_key)
    _assert_admission_denied(ip_key, account_key, 423, "ACCOUNT_LOCKED")

    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 2)
    _assert_admission_denied(ip_key, "account:keep:another", 423, "ACCOUNT_LOCKED")


@pytest.mark.parametrize("account, alias, other", [("admin", " Admin ", "new"), ("ÉI", " Éi ", "éi")])
def test_login_overload_rejects_new_key_before_verification(
    client, user_factory, limiter_clock, monkeypatch, account, alias, other
):
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 2)
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    user_factory(username=account)
    verified = []
    login = auth_service.login

    def track_login(session, username, password):
        verified.append(username)
        return login(session, username, password)

    monkeypatch.setattr(auth_service, "login", track_login)
    assert _login(client, "wrong", username=account).status_code == 401

    response = _login(client, "wrong", username=other)
    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "Layanan login sedang sibuk, coba lagi nanti",
        },
    }
    assert _login(client, "wrong", username=alias).status_code == 401
    response = _login(client, "wrong", username=account)
    assert response.status_code == 423
    assert response.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert verified == [account, alias.strip()]


@pytest.mark.parametrize("engine", ["tr_icu"], indirect=True)
def test_login_limiter_keeps_non_ascii_buckets_distinct_and_ascii_aliases_together(
    client_factory, limiter_clock, monkeypatch
):
    monkeypatch.setattr(ratelimit, "MAX_ATTEMPTS", 2)
    monkeypatch.setattr(ratelimit, "IP_MAX_ATTEMPTS", 4)
    first = client_factory(client=("first", 50000))
    second = client_factory(client=("second", 50000))
    assert _login(first, "wrong", username="\t ÉI \u00a0").status_code == 401
    assert _login(first, "wrong", username="Éi").status_code == 401
    response = _login(first, "wrong", username=" ÉI ")
    assert response.status_code == 423
    assert response.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert _login(first, "wrong", username="éi").status_code == 401
    response = _login(first, "wrong", username=" éI ")
    assert response.status_code == 401
    response = _login(first, "wrong", username="different-account")
    assert response.status_code == 423
    assert response.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert _login(second, "wrong", username=" Éi ").status_code == 401
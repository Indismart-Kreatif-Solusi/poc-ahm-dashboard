"""Login throttle per IP and per (IP, username)."""

import threading
import time
from itertools import count

from app.core.errors import AppError

MAX_ATTEMPTS = 10
IP_MAX_ATTEMPTS = 30
WINDOW_SECONDS = 60
MAX_KEYS = 2048

_lock = threading.Lock()
_failures: dict[str, list[tuple[float, int, int | None]]] = {}
_attempt_ids = count()


def _prune(now: float) -> None:
    stale = [
        key
        for key, attempts in _failures.items()
        if not attempts or now - attempts[-1][0] >= WINDOW_SECONDS
    ]
    for key in stale:
        del _failures[key]


def check_and_record(ip_key: str, account_key: str) -> int:
    """Reserve an attempt before verification; reject when either limit is full."""
    with _lock:
        now = time.monotonic()
        missing = 0

        for key, limit in ((ip_key, IP_MAX_ATTEMPTS), (account_key, MAX_ATTEMPTS)):
            attempts = _failures.get(key)
            if attempts is None:
                missing += 1
                continue

            expired = 0
            for started, _, _ in attempts:
                if now - started < WINDOW_SECONDS:
                    break
                expired += 1
            live = len(attempts) - expired
            if live >= limit:
                raise AppError(
                    423,
                    "ACCOUNT_LOCKED",
                    "Terlalu banyak percobaan login, coba lagi nanti",
                )
            if not live:
                del _failures[key]
                missing += 1
            elif expired:
                del attempts[:expired]

        if len(_failures) + missing > MAX_KEYS:
            _prune(now)
            if len(_failures) + missing > MAX_KEYS:
                raise AppError(
                    503,
                    "SERVICE_UNAVAILABLE",
                    "Layanan login sedang sibuk, coba lagi nanti",
                )

        reserved = next(_attempt_ids)
        reservation = (now, reserved, None)
        for key in (ip_key, account_key):
            attempts = _failures.get(key)
            if attempts is None:
                _failures[key] = [reservation]
            else:
                attempts.append(reservation)
        return reserved


def record_failure(account_key: str, reserved: int) -> None:
    with _lock:
        attempts = _failures.get(account_key, [])
        for index, (started, attempt_id, _) in enumerate(attempts):
            if attempt_id == reserved:
                attempts[index] = (started, attempt_id, next(_attempt_ids))
                break


def clear_account(account_key: str, through: int) -> None:
    with _lock:
        remaining = [
            entry
            for entry in _failures.get(account_key, [])
            if entry[1] != through and (entry[2] is None or entry[2] > through)
        ]
        if remaining:
            _failures[account_key] = remaining
        else:
            _failures.pop(account_key, None)


def release(key: str, reserved: int) -> None:
    with _lock:
        attempts = [entry for entry in _failures.get(key, []) if entry[1] != reserved]
        if attempts:
            _failures[key] = attempts
        else:
            _failures.pop(key, None)


def reset() -> None:
    with _lock:
        _failures.clear()

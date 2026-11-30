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
_last_prune = 0.0


def _prune(now: float, *, force: bool = False) -> None:
    global _last_prune
    if not force and now - _last_prune < WINDOW_SECONDS and len(_failures) < MAX_KEYS:
        return

    stale = [
        key
        for key, attempts in _failures.items()
        if not attempts or now - attempts[-1][0] >= WINDOW_SECONDS
    ]
    for key in stale:
        _failures.pop(key, None)

    if len(_failures) > MAX_KEYS:
        oldest = sorted(_failures.items(), key=lambda item: item[1][-1][0])
        for key, _ in oldest[: len(_failures) - MAX_KEYS]:
            _failures.pop(key, None)

    _last_prune = now


def check_and_record(ip_key: str, account_key: str) -> int:
    """Reserve an attempt before verification; reject when either limit is full."""
    with _lock:
        now = time.monotonic()
        _prune(now)

        for key, limit in ((ip_key, IP_MAX_ATTEMPTS), (account_key, MAX_ATTEMPTS)):
            attempts = [
                entry
                for entry in _failures.get(key, [])
                if now - entry[0] < WINDOW_SECONDS
            ]
            _failures[key] = attempts
            if len(attempts) >= limit:
                raise AppError(
                    423,
                    "ACCOUNT_LOCKED",
                    "Terlalu banyak percobaan login, coba lagi nanti",
                )

        reserved = next(_attempt_ids)
        _failures.setdefault(ip_key, []).append((now, reserved, None))
        _failures.setdefault(account_key, []).append((now, reserved, None))
        if len(_failures) > MAX_KEYS:
            _prune(now, force=True)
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
    global _last_prune
    with _lock:
        _failures.clear()
        _last_prune = 0.0

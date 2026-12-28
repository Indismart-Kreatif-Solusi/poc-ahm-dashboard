from collections.abc import Generator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from typing import TypeVar

import psycopg
from psycopg import Connection
from psycopg.abc import PQGen
from psycopg.errors import ConnectionTimeout, _WaitTimeout
from psycopg.rows import TupleRow
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine, ExceptionContext
from sqlalchemy.orm import Session

from app.config import settings

_T = TypeVar("_T")
_io_budget: ContextVar[tuple[float, float] | None] = ContextVar("database_io_budget", default=None)


class DatabaseIOTimeout(ConnectionTimeout):
    def __init__(self) -> None:
        super().__init__("Database I/O deadline expired")


@contextmanager
def limit_database_io(deadline: float, wait_timeout: float) -> Iterator[None]:
    """Apply a monotonic deadline and per-wait cap within the owning DB worker."""
    token = _io_budget.set((deadline, wait_timeout))
    try:
        yield
    finally:
        _io_budget.reset(token)


class _DatabaseConnection(Connection[TupleRow]):
    _io_expired = False

    def wait(self, gen: PQGen[_T], interval: float = 0.1, timeout: float | None = None) -> _T:
        if self._io_expired:
            # SQLAlchemy can swallow an error from cursor.close() before trying ROLLBACK.
            # Report the disconnect to it without running another command on the closed socket.
            raise DatabaseIOTimeout()
        budget = _io_budget.get()
        if budget is None:
            return super().wait(gen, interval=interval, timeout=timeout)

        remaining = min(budget[0] - monotonic(), budget[1])
        if timeout is not None:
            remaining = min(remaining, timeout)
        # Even at the deadline, allow local work such as resetting isolation on
        # pool checkin. Zero permits at most one nonblocking socket poll.
        try:
            return super().wait(gen, interval=interval, timeout=max(0.0, remaining))
        except _WaitTimeout:
            pass
        # This worker owns the connection. A timed-out command might still be active.
        self._io_expired = True
        self.close()
        raise DatabaseIOTimeout() from None


class _DatabaseDriver:
    """Use the scoped connection class without short-circuiting do_connect listeners."""

    @staticmethod
    def connect(*args, **kwargs) -> _DatabaseConnection:
        return _DatabaseConnection.connect(*args, **kwargs)

    def __getattr__(self, name: str):
        return getattr(psycopg, name)


def _handle_io_timeout(context: ExceptionContext) -> DatabaseIOTimeout | None:
    if isinstance(error := context.original_exception, DatabaseIOTimeout):
        # The closed socket is a real disconnect, but not a whole-pool failure.
        # Return the driver error so pre-ping propagates it instead of reconnecting.
        context.invalidate_pool_on_disconnect = False
        return error
    return None


def create_database_engine(url: URL, **options) -> Engine:
    engine = create_engine(url, module=_DatabaseDriver(), **options)
    event.listen(engine, "handle_error", _handle_io_timeout, retval=True)
    return engine


engine = create_database_engine(
    settings.database_url,
    hide_parameters=True,
    connect_args={"connect_timeout": 3},
    pool_pre_ping=True,
    pool_timeout=3,
    future=True,
)


def get_session() -> Generator[Session, None, None]:
    """Satu sesi per request; service melakukan commit, dependency rollback jika exception diteruskan."""
    with Session(engine, expire_on_commit=False) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
    isolation_level="REPEATABLE READ",
)


def get_session() -> Generator[Session, None, None]:
    """Satu session per request; commit/rollback ditangani service."""
    with Session(engine, expire_on_commit=False) as session:
        yield session

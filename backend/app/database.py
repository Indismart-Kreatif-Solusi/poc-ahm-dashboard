from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings

engine = create_engine(
    settings.database_url,
    hide_parameters=True,
    pool_pre_ping=True,
    pool_timeout=3,
    future=True,
)


def get_session() -> Generator[Session, None, None]:
    """Satu session per request; commit/rollback ditangani service."""
    with Session(engine, expire_on_commit=False) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise

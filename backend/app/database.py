from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings

engine = create_engine(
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

from collections.abc import Generator

from sqlmodel import Session, create_engine

from app.config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)


def get_session() -> Generator[Session, None, None]:
    """Dipakai lewat Depends(get_session): buka koneksi DB per request, lalu tutup lagi."""
    with Session(engine) as session:
        yield session

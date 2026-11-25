from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database import get_session
from app.models import Zone

DbSession = Annotated[Session, Depends(get_session)]


def ensure_zone(session: Session, zone_id: int) -> Zone:
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    return zone

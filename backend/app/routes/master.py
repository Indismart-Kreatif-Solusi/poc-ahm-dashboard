from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.database import get_session
from app.models.master import AreaListResponse, AreaRead
from app.services import master as service

router = APIRouter(prefix="/api/v1")


@router.get("/areas")
def get_areas(
    session: Annotated[Session, Depends(get_session)],
) -> AreaListResponse:
    areas = service.list_areas(session)
    return AreaListResponse(data=[AreaRead.from_row(a) for a in areas])

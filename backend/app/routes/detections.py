from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core import time
from app.core.envelope import ok
from app.deps import (
    CurrentUser,
    DbSession,
    use_repeatable_read,
)
from app.schemas.detections import DetectionListQuery
from app.services.detections import list_detections

router = APIRouter(prefix="/detections", tags=["detections"])


@router.get("", dependencies=[Depends(use_repeatable_read)])
def detection_list(
    request: Request,
    _: CurrentUser,
    session: DbSession,
    query: Annotated[DetectionListQuery, Query()],
) -> dict:
    data, meta = list_detections(
        session,
        query,
        as_of=time.now_utc(),
        media_base_url=request.state.detection_media_base_url,
    )
    return ok(data, meta)

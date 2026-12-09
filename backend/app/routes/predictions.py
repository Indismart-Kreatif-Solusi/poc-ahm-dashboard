from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.schemas.common import IsoDate
from app.services import predictions

router = APIRouter(
    prefix="/predictions",
    tags=["predictions"],
    dependencies=[Depends(use_repeatable_read)],
)


@router.get("/summary")
def predictions_summary(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    return ok(predictions.summary(session, day=date, zone_id=zone_id))


@router.get("/timeseries")
def predictions_timeseries(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
    granularity: Annotated[Literal["hour"], Query()] = "hour",
) -> dict:
    return ok(predictions.timeseries(session, day=date, zone_id=zone_id))


@router.get("/zones")
def predictions_zones(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
) -> dict:
    return ok(predictions.zones(session, day=date))

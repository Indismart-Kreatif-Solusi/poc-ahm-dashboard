from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.services import violations
from app.services.periods import Granularity
from app.services.violations import GroupBy, ViolationPeriodName


def _iso_date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError("Tanggal harus berformat YYYY-MM-DD")
    return parsed


_IsoDate = Annotated[date, BeforeValidator(_iso_date)]

router = APIRouter(
    prefix="/violations",
    tags=["violations"],
    dependencies=[Depends(use_repeatable_read)],
)


@router.get("/summary")
def violations_summary(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[ViolationPeriodName, Query()] = "today",
    start_date: Annotated[_IsoDate | None, Query()] = None,
    end_date: Annotated[_IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    return ok(
        violations.summary(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )


@router.get("/timeseries")
def violations_timeseries(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[ViolationPeriodName, Query()] = "today",
    start_date: Annotated[_IsoDate | None, Query()] = None,
    end_date: Annotated[_IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
    granularity: Annotated[Granularity | None, Query()] = None,
    include_entries: Annotated[bool, Query()] = False,
) -> dict:
    return ok(
        violations.timeseries(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
            granularity=granularity,
            include_entries=include_entries,
        )
    )


@router.get("/breakdown")
def violations_breakdown(
    _: CurrentUser,
    session: DbSession,
    group_by: Annotated[GroupBy, Query()],
    period: Annotated[ViolationPeriodName, Query()] = "today",
    start_date: Annotated[_IsoDate | None, Query()] = None,
    end_date: Annotated[_IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    return ok(
        violations.breakdown(
            session,
            group_by=group_by,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession
from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.services import master, occupancy
from app.services.periods import Granularity, PeriodName


def _use_repeatable_read(session: DbSession) -> None:
    # Run before CurrentUser uses the same dependency. Never change isolation
    # on a transaction that an injected session or connection already owns.
    if session.in_transaction():
        return
    bind = session.get_bind()
    if isinstance(bind, Connection) and bind.in_transaction():
        return
    session.connection(execution_options={"isolation_level": "REPEATABLE READ"})


router = APIRouter(
    prefix="/occupancy",
    tags=["occupancy"],
    dependencies=[Depends(_use_repeatable_read)],
)


@router.get("/summary")
def occupancy_summary(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    return ok(
        occupancy.summary(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )


@router.get("/zones")
def occupancy_zones(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    data, meta = occupancy.zones(
        session,
        period=period,
        start_date=start_date,
        end_date=end_date,
        zone_id=zone_id,
    )
    return ok(data, meta)


@router.get("/timeseries")
def occupancy_timeseries(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
    granularity: Annotated[Granularity | None, Query()] = None,
) -> dict:
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    return ok(
        occupancy.timeseries(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
            granularity=granularity,
        )
    )
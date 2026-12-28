from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.schemas.common import IsoDate
from app.services import violations
from app.services.periods import Granularity
from app.services.violations import GroupBy, TimeseriesPeriodName, ViolationPeriodName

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
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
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
    period: Annotated[TimeseriesPeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
    granularity: Annotated[Granularity | None, Query()] = None,
    include_entries: Annotated[bool, Query()] = False,
) -> dict:
    """Grafik pelanggaran dalam periode terpilih. `period=last_24_full_hours`
    hanya tersedia pada endpoint ini dan mengembalikan 24 bucket jam yang
    sudah selesai, tanpa jam berjalan. Gunakan `granularity=hour` atau hilangkan
    parameter itu, dan jangan kirim `start_date` atau `end_date`. Pelanggaran
    aturan ini menghasilkan `400 VALIDATION_ERROR` pada field terkait.

    `period_total` adalah jumlah seluruh bucket grafik, sedangkan
    `last_24h_total` menghitung 24 jam bergulir hingga waktu request, termasuk
    bagian jam berjalan. `entries` hanya disertakan jika `include_entries=true`.
    `shift` bernilai `null` di luar shift malam atau untuk bucket harian,
    dan `peak` bernilai `null` jika tidak ada pelanggaran pada grafik.
    """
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
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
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

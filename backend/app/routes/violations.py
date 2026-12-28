from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.common import ID_MAX, ID_MIN, IsoDate
from app.schemas.responses import ErrorResponse, SuccessResponse
from app.schemas.violations import (
    ViolationBreakdownData,
    ViolationSummaryData,
    ViolationTimeseriesData,
)
from app.services import violations
from app.services.periods import Granularity
from app.services.violations import GroupBy, TimeseriesPeriodName, ViolationPeriodName

router = APIRouter(
    prefix="/violations",
    tags=["violations"],
    dependencies=[Depends(use_repeatable_read)],
)


@router.get(
    "/summary",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[ViolationSummaryData], "description": "Ringkasan pelanggaran"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan"},
    },
)
def violations_summary(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[ViolationPeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """Ringkasan dengan cakupan zona yang terekam pada deteksi, termasuk zona nonaktif.

    `period=custom` memerlukan `start_date` dan `end_date` (inklusif, maksimal
    90 hari kalender WIB, dengan awal tidak di masa depan). Periode berjalan
    dibatasi sampai waktu permintaan.

    `rate_per_1000_entries` memakai jumlah event `people_flow` berarah `IN`
    dalam periode dan cakupan zona yang sama. `value` bernilai `null` jika
    `entries=0`. `top_zone` dan `top_camera` bernilai `null` jika tidak ada
    pelanggaran; `change_pct_vs_previous` bernilai `null` jika tidak ada
    pembanding atau jumlah pelanggaran sebelumnya nol.
    """
    return ok(
        violations.summary(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )


@router.get(
    "/timeseries",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[ViolationTimeseriesData], "description": "Deret waktu pelanggaran"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan"},
    },
)
def violations_timeseries(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[TimeseriesPeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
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


@router.get(
    "/breakdown",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[ViolationBreakdownData], "description": "Distribusi pelanggaran"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan"},
    },
)
def violations_breakdown(
    _: CurrentUser,
    session: DbSession,
    group_by: Annotated[GroupBy, Query()],
    period: Annotated[ViolationPeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """Distribusi pelanggaran dalam periode dan zona yang terekam pada deteksi.

    `period=custom` memerlukan `start_date` dan `end_date` (inklusif, maksimal
    90 hari kalender WIB, dengan awal tidak di masa depan). Periode berjalan
    dibatasi sampai waktu permintaan.

    Untuk `group_by=type`, `items[].key` adalah kode `restricted_zone` atau
    `safety_line` dan kedua tipe tetap dicantumkan jika hitungannya nol.
    Untuk `group_by=zone` atau `camera`, `key` adalah ID numerik master dan
    `label` adalah nama zona atau kode kamera; tanpa pelanggaran, `items=[]`.
    """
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

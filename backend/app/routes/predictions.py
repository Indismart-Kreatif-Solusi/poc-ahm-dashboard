from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.core.envelope import ok
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.common import ID_MAX, ID_MIN, IsoDate
from app.schemas.predictions import (
    PredictionSummaryData,
    PredictionTimeseriesData,
    PredictionZoneData,
)
from app.schemas.responses import ErrorResponse, SuccessResponse
from app.services import predictions

router = APIRouter(
    prefix="/predictions",
    tags=["predictions"],
    dependencies=[Depends(use_repeatable_read)],
)


@router.get(
    "/summary",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[PredictionSummaryData], "description": "Ringkasan prediksi okupansi"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan atau tidak aktif"},
    },
)
def predictions_summary(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """Ringkasan untuk tanggal WIB (default hari ini; tanggal mendatang ditolak).

    Tanpa `zone_id`, cakup semua zona aktif. `predicted_peak` bernilai `null`
    hanya jika tidak ada zona dalam cakupan yang pernah mencatat arus sebelum
    tanggal itu; zona yang belum pernah mencatat tidak mengosongkan prediksi total.
    `zones_over_threshold.zones` hanya memuat zona yang memiliki prediksi dan
    mencapai ambang; daftar ini dapat kosong. Puncak dihitung per 15 menit,
    sehingga bisa lebih tinggi dari titik per jam di grafik; `at` adalah awal
    15 menit itu.
    """
    return ok(predictions.summary(session, day=date, zone_id=zone_id))


@router.get(
    "/timeseries",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[PredictionTimeseriesData], "description": "Deret waktu prediksi okupansi"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona filter tidak ditemukan atau tidak aktif"},
    },
)
def predictions_timeseries(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ID_MIN, le=ID_MAX)] = None,
    granularity: Annotated[Literal["hour"], Query()] = "hour",
) -> dict:
    """Grafik okupansi per jam untuk tanggal WIB (default hari ini; tanggal mendatang ditolak).

    Hanya `granularity=hour` yang didukung. Tanpa `zone_id`, cakup semua zona aktif.
    `actual` dan `predicted` adalah isi pada akhir jam; untuk jam berjalan, `actual`
    adalah isi saat request. `actual` bernilai `null` untuk jam yang belum mulai.
    `predicted`, `lower`, dan `upper` bernilai `null` bila tidak ada zona
    dalam cakupan yang pernah mencatat arus sebelum tanggal itu. `now` bernilai
    `null` untuk tanggal lampau.
    """
    return ok(predictions.timeseries(session, day=date, zone_id=zone_id))


@router.get(
    "/zones",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[list[PredictionZoneData]], "description": "Prediksi per zona aktif"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
    },
)
def predictions_zones(
    _: CurrentUser,
    session: DbSession,
    date: Annotated[IsoDate | None, Query()] = None,
) -> dict:
    """Prediksi tiap zona aktif tanpa filter zona; hasilnya `[]` jika tidak ada zona aktif.

    Tanggal menggunakan WIB (default hari ini; tanggal mendatang ditolak).
    `current_count` dihitung untuk tanggal tersebut. Jika prediksi zona tidak
    tersedia, `predicted_peak`, `predicted_utilization_pct`, `status`, dan
    `status_label` bernilai `null`. Puncak dihitung per 15 menit; `at` adalah
    awal 15 menit itu.
    """
    return ok(predictions.zones(session, day=date))

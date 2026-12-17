from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core import time
from app.core.envelope import ok
from app.deps import (
    CurrentUser,
    DbSession,
    use_repeatable_read,
)
from app.schemas.detections import (
    DetectionListQuery,
    DetectionListResponse,
)
from app.schemas.responses import ErrorResponse
from app.services.detections import list_detections

router = APIRouter(prefix="/detections", tags=["detections"])


@router.get(
    "",
    dependencies=[Depends(use_repeatable_read)],
    response_model=None,
    responses={
        200: {"model": DetectionListResponse, "description": "Riwayat deteksi berpaginasi"},
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {"model": ErrorResponse, "description": "`NOT_FOUND`: zona atau kamera filter tidak ditemukan"},
    },
)
def detection_list(
    request: Request,
    _: CurrentUser,
    session: DbSession,
    query: Annotated[DetectionListQuery, Query()],
) -> dict:
    """Riwayat deteksi berpaginasi. Zona mengikuti catatan saat deteksi,
    bukan penempatan kamera saat ini. Tanpa tanggal, gunakan hari ini (WIB)
    hingga waktu request. Untuk rentang kustom, kirim kedua tanggal.

    `people_flow` memiliki `direction`; `violation_type` dan kedua URL media
    bernilai `null`. `safe_zone_violation` memiliki `violation_type` dan
    `direction: null`.
    `snapshot_url` dan `thumbnail_url` selalu ada sebagai properti; masing-masing
    `null` bila key media yang sesuai tidak tercatat. URL bukan jaminan objek
    tersedia di CDN. Halaman di luar hasil tetap membawa `meta` dan `data: []`.
    """
    data, meta = list_detections(
        session,
        query,
        as_of=time.now_utc(),
        media_base_url=request.state.detection_media_base_url,
    )
    return ok(data, meta)

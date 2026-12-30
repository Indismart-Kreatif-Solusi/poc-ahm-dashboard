from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.adapters.detection_export import DetectionExportResponse
from app.core import time
from app.core.envelope import ok
from app.core.errors import AppError
from app.deps import (
    CurrentUser,
    DbSession,
    require_verified_access_payload,
    use_repeatable_read,
)
from app.schemas.detections import (
    DetectionExportQuery,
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
    hingga waktu request; bila belum ada yang cocok hari ini, gunakan hari
    terakhir yang punya data cocok. Untuk rentang kustom, kirim kedua tanggal.

    `people_flow` memiliki `direction`; `violation_type` dan kedua URL media
    bernilai `null`. `safe_zone_violation` memiliki `violation_type` dan
    `direction: null`.
    `snapshot_url` dan `thumbnail_url` selalu ada sebagai properti; masing-masing
    `null` bila key media yang sesuai tidak tercatat. URL bukan jaminan objek
    tersedia di CDN. Halaman di luar hasil tetap membawa `meta` dan `data: []`.

    Pagination bernomor adalah default; `total` dan `total_pages` berlaku per
    request, bukan untuk seluruh penelusuran saat data berubah. Untuk
    penelusuran berurutan, kirim `pagination=cursor` tanpa `page`. Lanjutkan
    dengan `cursor=meta.next_cursor` menggunakan filter dan urutan yang sama.
    `per_page` boleh berubah. Mode ini mengembalikan `meta.per_page` dan
    `meta.next_cursor` (`null` pada akhir hasil). Rentang WIB dan cutoff dari
    halaman pertama dipertahankan, tetapi data tetap dibaca per request.
    Cursor tidak valid atau kombinasi parameter yang salah mendapat `400`.
    """
    if query.pagination == "cursor" and "page" in request.query_params:
        message = "page tidak boleh dikirim dalam mode cursor"
        raise AppError(400, "VALIDATION_ERROR", message, [{"field": "page", "message": message}])
    if query.cursor is not None and query.pagination != "cursor":
        message = "cursor memerlukan pagination=cursor"
        raise AppError(400, "VALIDATION_ERROR", message, [{"field": "cursor", "message": message}])
    data, meta = list_detections(
        session,
        query,
        as_of=time.now_utc(),
        media_base_url=request.state.detection_media_base_url,
    )
    return ok(data, meta)


@router.get(
    "/export",
    status_code=200,
    response_class=Response,
    response_model=None,
    responses={
        200: {
            "description": "Ekspor History Deteksi",
            "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
            "headers": {
                "Content-Disposition": {
                    "description": 'attachment; filename="history-deteksi_{start_date}_{end_date}.csv"',
                    "schema": {"type": "string"},
                },
            },
        },
        401: {
            "model": ErrorResponse,
            "description": "Bearer atau sesi tidak valid atau kedaluwarsa",
        },
        404: {
            "model": ErrorResponse,
            "description": "`NOT_FOUND`: zona atau kamera filter tidak ditemukan",
        },
        503: {
            "model": ErrorResponse,
            "description": "`SERVICE_UNAVAILABLE`: ekspor sibuk atau waktu persiapan habis",
        },
    },
)
async def detection_export(
    request: Request,
    payload: Annotated[dict, Depends(require_verified_access_payload)],
    query: Annotated[DetectionExportQuery, Query()],
) -> DetectionExportResponse:
    """Unduh CSV menggunakan filter, urutan, dan zona historis seperti daftar
    deteksi, tanpa `page` atau `per_page`. `q` mencari bagian nama kamera
    tanpa membedakan kapitalisasi, atau mencocokkan ID/kode event. Parameter
    `has_snapshot` memfilter apakah key snapshot tercatat, tanpa mengecek
    thumbnail atau keberadaan objek di CDN.

    Kirim `start_date` dan `end_date` bersama (YYYY-MM-DD, WIB, maksimal 90 hari
    inklusif), atau hilangkan keduanya untuk hari ini. Tanggal awal tidak boleh
    setelah tanggal akhir atau di masa depan; akhir dibatasi waktu request.
    Input tidak valid menghasilkan `400 VALIDATION_ERROR`. Hasil daftar dan
    ekspor hanya sebanding jika filter, cutoff, dan data sama.

    Kesalahan sebelum header dikirim berbentuk JSON. Status `200` menandai
    awal transfer CSV, bukan bahwa seluruh file sudah diterima.
    """
    return DetectionExportResponse(
        request,
        query,
        payload,
        as_of=time.now_utc(),
    )

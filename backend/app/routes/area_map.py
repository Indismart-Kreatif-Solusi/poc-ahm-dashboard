from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator

from app.core.envelope import ok
from app.core.time import now_utc
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.area_map import MapResponse
from app.schemas.common import ID_MAX, ID_MIN
from app.schemas.responses import ErrorResponse
from app.services.area_map import read_area_map

router = APIRouter(tags=["map"], dependencies=[Depends(use_repeatable_read)])


def _floor_id(value):
    if isinstance(value, str) and not (value.isascii() and value.isdecimal()):
        raise ValueError("ID lantai harus bilangan bulat positif")
    return value


@router.get(
    "/map",
    response_model=MapResponse,
    responses={
        401: {"model": ErrorResponse, "description": "Bearer atau sesi tidak valid atau kedaluwarsa"},
        404: {
            "model": ErrorResponse,
            "description": "Lantai tidak aktif, tidak ditemukan, atau denah belum dikonfigurasi",
        },
    },
)
def area_map(
    _: CurrentUser,
    session: DbSession,
    floor: Annotated[int | None, BeforeValidator(_floor_id), Query(ge=ID_MIN, le=ID_MAX)] = None,
) -> dict:
    """Denah satu lantai. Tanpa `floor`, pilih lantai aktif dengan ID terkecil;
    jika denahnya belum dikonfigurasi, `404` tanpa beralih ke lantai lain.

    Koordinat `(x, y)` relatif terhadap lebar dan tinggi gambar, dalam rentang
    0 sampai 1. `zones` hanya berisi zona aktif dengan poligon berluas nonnol.
    `cameras` hanya memuat marker yang sudah dikalibrasi pada zona aktif di
    lantai tersebut, termasuk kamera offline. Marker ditentukan oleh zona
    kamera, bukan oleh letaknya di dalam poligon; marker tetap dapat tampil
    tanpa poligon zonanya.
    Denah yang sudah dikonfigurasi tetap mengembalikan `200` dengan daftar
    `zones` atau `cameras` kosong jika tidak ada geometri yang dapat ditampilkan.
    """
    return ok(read_area_map(session, floor_id=floor, as_of=now_utc()))

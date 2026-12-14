from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator

from app.core.envelope import ok
from app.core.time import now_utc
from app.deps import CurrentUser, DbSession, use_repeatable_read
from app.schemas.area_map import MapResponse
from app.services.area_map import read_area_map

router = APIRouter(tags=['map'], dependencies=[Depends(use_repeatable_read)])


def _floor_id(value):
    if isinstance(value, str) and not (value.isascii() and value.isdecimal()):
        raise ValueError('ID lantai harus bilangan bulat positif')
    return value


@router.get('/map', response_model=MapResponse, responses={
    401: {'description': 'Bearer tidak valid'},
    404: {'description': 'Lantai tidak ditemukan atau denah belum dikonfigurasi'},
})
def area_map(
    _: CurrentUser,
    session: DbSession,
    floor: Annotated[int | None, BeforeValidator(_floor_id), Query(ge=1, le=2147483647)] = None,
) -> dict:
    """Denah dan objek terpetakan pada satu lantai. Default: lantai aktif ber-ID terkecil."""
    return ok(read_area_map(session, floor_id=floor, as_of=now_utc()))

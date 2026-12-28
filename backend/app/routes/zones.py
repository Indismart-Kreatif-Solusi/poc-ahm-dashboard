from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.core.envelope import ok
from app.deps import AdminUser, CurrentUser, DbSession
from app.schemas.common import ID_MAX, ID_MIN
from app.schemas.responses import ErrorResponse, SuccessResponse
from app.schemas.zones import ZoneItem, ZoneListResponse, ZoneType, ZoneWrite
from app.services import master

router = APIRouter(prefix="/zones", tags=["zones"])


@router.get(
    "",
    response_model=None,
    responses={
        200: {"model": ZoneListResponse, "description": "Zona aktif, jumlah dan kapasitas sesuai filter"},
        401: {"model": ErrorResponse},
    },
)
def list_zones(
    _: CurrentUser,
    session: DbSession,
    type: Annotated[ZoneType | None, Query()] = None,
) -> dict:
    zones = master.list_zones(session, type)
    return ok(
        [master.zone_item(zone) for zone in zones],
        {
            "total": len(zones),
            "total_capacity": sum(zone.capacity for zone in zones),
        },
    )


@router.post(
    "",
    status_code=201,
    response_model=None,
    responses={
        201: {"model": SuccessResponse[ZoneItem]},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse, "description": "Hanya admin yang boleh membuat zona"},
        409: {"model": ErrorResponse, "description": "Nama zona sudah dipakai"},
        500: {"model": ErrorResponse, "description": "Lantai aktif belum dikonfigurasi"},
    },
)
def create_zone(body: ZoneWrite, session: DbSession, _: AdminUser) -> dict:
    data = master.create_zone(
        session, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(data)


@router.put(
    "/{zone_id}",
    response_model=None,
    responses={
        200: {"model": SuccessResponse[ZoneItem]},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse, "description": "Hanya admin yang boleh mengubah zona"},
        404: {"model": ErrorResponse, "description": "Zona tidak ditemukan"},
        409: {"model": ErrorResponse, "description": "Nama zona sudah dipakai"},
    },
)
def update_zone(
    zone_id: Annotated[int, Path(ge=ID_MIN, le=ID_MAX)],
    body: ZoneWrite,
    session: DbSession,
    _: AdminUser,
) -> dict:
    data = master.update_zone(
        session, zone_id, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(data)


@router.delete(
    "/{zone_id}",
    status_code=204,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse, "description": "Hanya admin yang boleh menghapus zona"},
        404: {"model": ErrorResponse, "description": "Zona tidak ditemukan"},
        409: {"model": ErrorResponse, "description": "Zona masih dipakai kamera atau data terkait"},
    },
)
def delete_zone(
    zone_id: Annotated[int, Path(ge=ID_MIN, le=ID_MAX)],
    session: DbSession,
    _: AdminUser,
) -> Response:
    master.delete_zone(session, zone_id)
    return Response(status_code=204)
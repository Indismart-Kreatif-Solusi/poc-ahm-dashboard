from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.core.envelope import ok
from app.deps import AdminUser, CurrentUser, DbSession
from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.schemas.zones import ZoneType, ZoneWrite
from app.services import master

router = APIRouter(prefix="/zones", tags=["zones"])


@router.get("")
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


@router.post("", status_code=201)
def create_zone(body: ZoneWrite, session: DbSession, _: AdminUser) -> dict:
    data = master.create_zone(
        session, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(data)


@router.put("/{zone_id}")
def update_zone(
    zone_id: Annotated[int, Path(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)],
    body: ZoneWrite,
    session: DbSession,
    _: AdminUser,
) -> dict:
    data = master.update_zone(
        session, zone_id, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(data)


@router.delete("/{zone_id}", status_code=204)
def delete_zone(
    zone_id: Annotated[int, Path(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)],
    session: DbSession,
    _: AdminUser,
) -> Response:
    master.delete_zone(session, zone_id)
    return Response(status_code=204)
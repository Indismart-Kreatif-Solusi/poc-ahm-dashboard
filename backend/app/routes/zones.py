from typing import Literal

from fastapi import APIRouter, Query, Response

from app.core.envelope import ok
from app.core.errors import AppError
from app.deps import DbSession
from app.models import Zone
from app.schemas import ZoneWrite
from app.services import master

router = APIRouter(prefix="/zones", tags=["zones"])


def _item(zone: Zone) -> dict:
    return {**master.zone_ref(zone), "capacity": zone.capacity}


@router.get("")
def list_zones(
    session: DbSession,
    type: Literal["parking", "entry_access", "exit_access"] | None = Query(None),
) -> dict:
    zones = master.list_zones(session, type)
    return ok(
        [_item(zone) for zone in zones],
        {
            "total": len(zones),
            "total_capacity": sum(zone.capacity for zone in zones),
        },
    )


@router.post("", status_code=201)
def create_zone(body: ZoneWrite, session: DbSession) -> dict:
    zone = master.create_zone(
        session, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(_item(zone))


@router.put("/{zone_id}")
def update_zone(zone_id: int, body: ZoneWrite, session: DbSession) -> dict:
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    zone = master.update_zone(
        session, zone, name=body.name, type_=body.type, capacity=body.capacity
    )
    return ok(_item(zone))


@router.delete("/{zone_id}", status_code=204)
def delete_zone(zone_id: int, session: DbSession) -> Response:
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
    master.delete_zone(session, zone)
    return Response(status_code=204)

from typing import Literal

from fastapi import APIRouter, Query, Response

from app.core.envelope import ok
from app.core.errors import AppError
from app.deps import DbSession, ensure_zone
from app.models import Camera
from app.schemas import CameraWrite
from app.services import master

router = APIRouter(prefix="/cameras", tags=["cameras"])


@router.get("")
def list_cameras(
    session: DbSession,
    status: Literal["online", "offline"] | None = Query(None),
    zone_id: int | None = Query(None),
) -> dict:
    if zone_id is not None:
        ensure_zone(session, zone_id)
    rows = master.list_cameras(session, status=status, zone_id=zone_id)
    data = [master.camera_detail(camera, zone) for camera, zone in rows]
    return ok(data, master.camera_counts(session))


@router.post("", status_code=201)
def create_camera(
    body: CameraWrite,
    session: DbSession,
) -> dict:
    camera = master.create_camera(
        session,
        name=body.name,
        stream_url=body.stream_url,
        zone_id=body.zone_id,
        is_active=body.is_active,
    )
    zone = ensure_zone(session, camera.zone_id)
    return ok(master.camera_detail(camera, zone))


@router.put("/{camera_id}")
def update_camera(
    camera_id: int,
    body: CameraWrite,
    session: DbSession,
) -> dict:
    camera = session.get(Camera, camera_id)
    if camera is None:
        raise AppError(404, "NOT_FOUND", "Kamera tidak ditemukan")
    camera = master.update_camera(
        session,
        camera,
        name=body.name,
        stream_url=body.stream_url,
        zone_id=body.zone_id,
        is_active=body.is_active,
    )
    zone = ensure_zone(session, camera.zone_id)
    return ok(master.camera_detail(camera, zone))


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: int, session: DbSession) -> Response:
    camera = session.get(Camera, camera_id)
    if camera is None:
        raise AppError(404, "NOT_FOUND", "Kamera tidak ditemukan")
    master.delete_camera(session, camera)
    return Response(status_code=204)

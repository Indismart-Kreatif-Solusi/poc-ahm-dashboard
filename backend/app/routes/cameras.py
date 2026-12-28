from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from starlette.responses import StreamingResponse

from app.adapters.sse import CameraEventStreamResponse, c6_stream
from app.core.envelope import ok
from app.deps import AdminUser, CurrentUser, DbSession, use_repeatable_read
from app.schemas.cameras import (
    ZONE_ID_MAX,
    ZONE_ID_MIN,
    CameraEventStreamQuery,
    CameraUpdate,
    CameraWrite,
)
from app.schemas.common import IsoDate
from app.services import camera_events, master
from app.services.camera_event_stream import CameraEventStream
from app.services.periods import PeriodName

router = APIRouter(prefix="/cameras", tags=["cameras"])


@router.get("", dependencies=[Depends(use_repeatable_read)])
def list_cameras(
    _: CurrentUser,
    session: DbSession,
    status: Annotated[Literal["online", "offline"] | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    rows = master.list_cameras(session, status=status, zone_id=zone_id)
    data = [master.camera_detail(camera, zone) for camera, zone in rows]
    return ok(data, master.camera_counts(session))


@router.post("", status_code=201)
def create_camera(
    body: CameraWrite,
    session: DbSession,
    _: AdminUser,
) -> dict:
    data = master.create_camera(
        session,
        name=body.name,
        stream_url=body.stream_url,
        zone_id=body.zone_id,
        is_active=body.is_active,
    )
    return ok(data)


@router.get("/event-counts", dependencies=[Depends(use_repeatable_read)])
def camera_event_counts(
    _: CurrentUser,
    session: DbSession,
    period: Annotated[PeriodName, Query()] = "today",
    start_date: Annotated[IsoDate | None, Query()] = None,
    end_date: Annotated[IsoDate | None, Query()] = None,
    zone_id: Annotated[int | None, Query(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)] = None,
) -> dict:
    if zone_id is not None:
        master.ensure_zone(session, zone_id)
    return ok(
        camera_events.camera_event_counts(
            session,
            period=period,
            start_date=start_date,
            end_date=end_date,
            zone_id=zone_id,
        )
    )


@router.get("/event-counts/stream")
def camera_event_counts_stream(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    stream: Annotated[CameraEventStream, Depends(c6_stream)],
    query: Annotated[CameraEventStreamQuery, Query()],
) -> StreamingResponse:
    # Only IDs, claims, and the stream leave this route: the request session is
    # closed before the adapter starts waiting for its first snapshot.
    user_id = cast(int, user.id)
    access_payload = request.state.access_payload
    if query.zone_id is not None:
        master.ensure_zone(session, query.zone_id)
    session.close()
    return CameraEventStreamResponse(
        stream,
        zone_id=query.zone_id,
        user_id=user_id,
        access_payload=access_payload,
    )


@router.put("/{camera_id}")
def update_camera(
    camera_id: Annotated[int, Path(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)],
    body: CameraUpdate,
    session: DbSession,
    _: AdminUser,
) -> dict:
    """Simpan perubahan kamera. `is_active` yang tidak dikirim dipertahankan.

    Pindah ke lantai lain menghapus posisi marker sampai dikalibrasi ulang.
    """
    data = master.update_camera(
        session,
        camera_id,
        name=body.name,
        stream_url=body.stream_url,
        zone_id=body.zone_id,
        is_active=body.is_active,
    )
    return ok(data)


@router.delete("/{camera_id}", status_code=204)
def delete_camera(
    camera_id: Annotated[int, Path(ge=ZONE_ID_MIN, le=ZONE_ID_MAX)],
    session: DbSession,
    _: AdminUser,
) -> Response:
    master.delete_camera(session, camera_id)
    return Response(status_code=204)

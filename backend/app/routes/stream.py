from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response
from starlette.responses import StreamingResponse

from app.adapters.sse import CameraEventStreamResponse, live_stream
from app.deps import CurrentUser, DbSession
from app.schemas.responses import ErrorResponse
from app.services.event_stream import EventStream

router = APIRouter(prefix="/stream", tags=["stream"])


@router.get(
    "/events",
    response_class=Response,
    responses={
        200: {
            "description": (
                "Event dashboard: occupancy.updated, detection.created, "
                "violation.created, camera.status_changed"
            ),
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        },
        401: {"model": ErrorResponse},
        429: {"model": ErrorResponse, "description": "Kuota stream pengguna tercapai"},
        503: {"model": ErrorResponse, "description": "Stream belum tersedia"},
    },
)
def live_events_stream(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    stream: Annotated[EventStream, Depends(live_stream)],
) -> StreamingResponse:
    """Okupansi, deteksi, pelanggaran, dan status kamera; tidak ada replay.

    `data` tiap event adalah JSON tanpa pembungkus `{success,data}`. Ambil ulang
    data REST setiap kali tersambung ulang.
    """
    # Only IDs, claims, and the stream leave this route: the request session is
    # closed before the adapter starts waiting for its first snapshot.
    user_id = cast(int, user.id)
    access_payload = request.state.access_payload
    session.close()
    return CameraEventStreamResponse(
        stream,
        # EventStream shares its pending ids across filters, so never pass a zone.
        zone_id=None,
        user_id=user_id,
        access_payload=access_payload,
    )

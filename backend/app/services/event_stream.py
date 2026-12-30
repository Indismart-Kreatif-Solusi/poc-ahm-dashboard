"""Live dashboard events: occupancy, new detections, and camera status.

Every pass reads one database snapshot and sends it to all subscribers. Unlike
the camera counts, detections are not replaceable by a newer frame: an id stays
pending until a pass publishes it, and a subscriber that cannot keep up is
closed instead of skipping events.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi.sse import format_sse_event
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlmodel import col

from app.core.time import now_utc, to_wib, wib_day, wib_day_bounds
from app.models import Camera, Detection
from app.services import detections, occupancy
from app.services.camera_event_stream import (
    CHANNEL,
    MAX_STREAMS,
    NotifyStream,
    Snapshot,
    Subscription,
)

LIVE_CHANNEL = "live_events_changed"
_MAX_STREAMS_PER_USER = 8
_REFRESH_INTERVAL = timedelta(seconds=20)
_LOOKBACK = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class LiveRead:
    """One pass: O1 data, new D1 items, camera statuses, and ids not yet due."""

    summary: dict
    zones: list[dict]
    items: list[dict]
    cameras: dict[int, str]
    deferred: set[int]


def _encode(event: str, data: dict) -> bytes:
    return format_sse_event(
        event=event,
        data_str=json.dumps(data, separators=(",", ":"), ensure_ascii=False),
    )


class EventStream(NotifyStream):
    """Occupancy snapshots plus every detection inserted while connected."""

    channels = (CHANNEL, LIVE_CHANNEL)
    application_name = "ahm-live-listener"
    queue_size = 8

    def __init__(
        self,
        engine: Engine,
        *,
        media_base_url: str,
        now: Callable[[], datetime] = now_utc,
        coalesce_ms: int = 1000,
        query_timeout_s: float = 4,
    ) -> None:
        super().__init__(
            engine, now=now, coalesce_ms=coalesce_ms, query_timeout_s=query_timeout_s
        )
        self._media_base_url = media_base_url
        # Only the event loop touches _pending; the reader thread gets _batch.
        self._pending: set[int] = set()
        self._batch: tuple[int, ...] = ()
        self._camera_status: dict[int, str] = {}

    def _limits(self) -> tuple[int, int]:
        return MAX_STREAMS, _MAX_STREAMS_PER_USER

    def _forget(self) -> None:
        self._pending.clear()
        self._camera_status.clear()

    def _reset_idle_failure_episode(self) -> None:
        super()._reset_idle_failure_episode()
        self._forget()

    def _listener_failed(self) -> None:
        super()._listener_failed()
        self._forget()

    def _on_notify(self, channel: str, payload: str) -> None:
        if channel == LIVE_CHANNEL and self._filters:
            if payload == "*":
                # The ids are unknown, so clients must reconnect and refetch.
                self._pending.clear()
                for subscribers in self._filters.values():
                    for subscription in subscribers:
                        subscription.closed.set()
                return
            self._pending.update(map(int, payload.split(",")))
        super()._on_notify(channel, payload)

    async def _run_pass(self) -> None:
        self._batch = tuple(self._pending)
        await super()._run_pass()

    def _read_rows(
        self, zone_id: int | None, as_of: datetime
    ) -> tuple[LiveRead | None, datetime | None]:
        batch = self._batch
        with self._read_gate.slot(self._query_timeout_s + 0.5):
            if self._closed:
                return None, None
            with Session(self._engine) as session:
                session.connection(
                    execution_options={"isolation_level": "REPEATABLE READ"}
                )
                self._apply_timeout(session)
                summary, zones = occupancy.summary_with_zones(
                    session,
                    period="today",
                    start_date=None,
                    end_date=None,
                    zone_id=zone_id,
                    as_of=as_of,
                )
                items = detections.items_by_ids(
                    session,
                    batch,
                    start=min(wib_day_bounds(wib_day(as_of))[0], as_of - _LOOKBACK),
                    end=as_of,
                    media_base_url=self._media_base_url,
                )
                detected_at = col(Detection.detected_at)
                deferred = set(batch)
                if batch:
                    deferred.intersection_update(
                        session.scalars(
                            select(col(Detection.id)).where(
                                col(Detection.id).in_(batch), detected_at >= as_of
                            )
                        )
                    )
                cameras = {
                    camera_id: "online" if is_active and is_online else "offline"
                    for camera_id, is_active, is_online in session.execute(
                        select(
                            col(Camera.id), col(Camera.is_active), col(Camera.is_online)
                        )
                    )
                    if camera_id is not None
                }
                refresh_at = as_of + _REFRESH_INTERVAL
                next_detection = session.scalar(
                    select(detected_at)
                    .where(detected_at >= as_of, detected_at < refresh_at)
                    .order_by(detected_at)
                    .limit(1)
                )
                next_due = refresh_at
                if next_detection is not None:
                    # Future-stamped rows are coalesced like notifications.
                    next_due = max(
                        next_detection, as_of + timedelta(seconds=self._coalesce_s)
                    )
                return LiveRead(summary, zones, items, cameras, deferred), next_due

    def _publish(
        self,
        audience: set[Subscription],
        result: LiveRead | None,
        *,
        day: date,
        as_of: datetime,
        recovering: bool,
    ) -> None:
        if result is None:
            return
        snapshot = Snapshot(
            day=day,
            as_of=as_of,
            frame=_encode("occupancy.updated", {**result.summary, "zones": result.zones}),
        )
        frames: list[bytes] = []
        for item in result.items:
            frames.append(_encode("detection.created", item))
            if item["type"] == "safe_zone_violation":
                frames.append(_encode("violation.created", item))
        changed_at = to_wib(as_of).isoformat()
        for camera_id, status in result.cameras.items():
            if self._camera_status.get(camera_id, status) != status:
                frames.append(
                    _encode(
                        "camera.status_changed",
                        {
                            "camera_id": camera_id,
                            "status": status,
                            "changed_at": changed_at,
                        },
                    )
                )
        messages: list[Snapshot | bytes] = [snapshot]
        if frames:
            # One item without a cutoff, so a stale snapshot cannot take it along.
            messages.append(b"".join(frames))
        for subscription in audience:
            try:
                for message in messages:
                    subscription.snapshots.put_nowait(message)
            except asyncio.QueueFull:
                subscription.closed.set()

        # Only now are the ids delivered; ones notified during the read stay.
        self._pending = self._pending.difference(self._batch) | result.deferred
        self._camera_status = result.cameras

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from c6_helpers import Clock

from app.adapters.sse import CameraEventStreamResponse
from app.core.time import wib_day
from app.services.camera_event_stream import Snapshot, Subscription

pytestmark = pytest.mark.anyio
BASE = datetime(2026, 1, 1, 3, tzinfo=UTC)


class _Source:
    engine = validate_gate = validate_semaphore = None

    def __init__(self, subscription):
        self.subscription = subscription

    @asynccontextmanager
    async def subscribe(self, *, zone_id, user_id):
        yield self.subscription

    def refresh(self, zone_id):
        pass


async def test_bytes_queued_before_the_first_snapshot_are_skipped():
    sub = Subscription(None, 1)
    sub.snapshots = asyncio.Queue()
    sub.snapshots.put_nowait(b"data: early\n\n")
    sub.snapshots.put_nowait(Snapshot(day=wib_day(BASE), as_of=BASE, frame=b"data: first\n\n"))
    messages, done = [], asyncio.Event()

    async def receive():
        await done.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)
        if message.get("body"):
            done.set()

    response = CameraEventStreamResponse(
        _Source(sub), zone_id=None, user_id=1, access_payload={}, now=Clock(BASE)
    )
    await asyncio.wait_for(response({"type": "http"}, receive, send), 5)
    assert messages[0]["status"] == 200
    assert messages[1]["body"] == b"data: first\n\n"

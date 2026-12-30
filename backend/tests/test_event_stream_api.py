"""Live events SSE: HTTP contract and application shutdown."""

import pytest
from c6_helpers import committed_auth, master_rows
from test_camera_event_stream_api import _data, _live_request, _wait_data

from app.main import _HealthProbe, app
from app.services.camera_event_stream import CameraEventStream
from app.services.event_stream import EventStream

PATH = "/api/v1/stream/events"


def test_events_stream_requires_bearer(client):
    assert client.get(PATH).status_code == 401


@pytest.mark.anyio
async def test_events_stream_sends_occupancy_first(engine):
    with master_rows(engine), committed_auth(engine) as auth:
        stream = EventStream(engine, media_base_url="https://cdn.example")
        try:
            async with _live_request(stream, auth, path=PATH, state_key="live_stream") as (_, messages):
                await _wait_data(messages, 1)
        finally:
            await stream.aclose()
    assert messages[0]["status"] == 200
    assert dict(messages[0]["headers"])[b"content-type"].startswith(b"text/event-stream")
    assert _data(messages)[0].startswith(b"event: occupancy.updated")


@pytest.mark.anyio
@pytest.mark.parametrize("failing", [CameraEventStream, EventStream, _HealthProbe])
async def test_shutdown_closes_every_resource_when_one_close_fails(monkeypatch, failing):
    resources = (CameraEventStream, EventStream, _HealthProbe)
    closed = set()

    async def aclose(resource):
        closed.add(type(resource))
        if type(resource) is failing:
            raise RuntimeError("close failed")

    for resource in resources:
        monkeypatch.setattr(resource, "aclose", aclose)

    with pytest.raises(RuntimeError, match="close failed"):
        async with app.router.lifespan_context(app) as state:
            assert state is not None
            assert isinstance(state["live_stream"], EventStream)

    assert closed == set(resources)

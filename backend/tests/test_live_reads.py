from datetime import UTC, datetime, timedelta
from typing import Any

from app.services import detections, occupancy

AS_OF = datetime(2026, 1, 1, 3, tzinfo=UTC)


def test_summary_with_zones_keeps_o1_output(session, zone_factory, camera_factory, detection_factory):
    zone = zone_factory()
    detection_factory(zone, camera_factory(zone), detected_at=AS_OF - timedelta(hours=1))
    kwargs: dict[str, Any] = dict(period="today", start_date=None, end_date=None, zone_id=None, as_of=AS_OF)
    data, zones = occupancy.summary_with_zones(session, **kwargs)
    assert data == occupancy.summary(session, **kwargs)
    assert "zones" not in data
    row = next(item for item in zones if item["id"] == zone.id)
    assert set(row) == {"id", "current_count", "utilization_pct", "status"}
    assert row["current_count"] == 1


def test_items_by_ids_applies_window(session, zone_factory, camera_factory, detection_factory):
    zone = zone_factory()
    camera = camera_factory(zone)
    old = detection_factory(zone, camera, detected_at=AS_OF - timedelta(days=2))
    first = detection_factory(zone, camera, detected_at=AS_OF - timedelta(minutes=2))
    second = detection_factory(zone, camera, detected_at=AS_OF - timedelta(minutes=1))
    ahead = detection_factory(zone, camera, detected_at=AS_OF)
    items = detections.items_by_ids(
        session, [second.id, old.id, ahead.id, first.id],
        start=AS_OF - timedelta(hours=1), end=AS_OF, media_base_url="https://cdn.example",
    )
    assert [item["id"] for item in items] == [first.id, second.id]
    assert items[0]["snapshot_url"] is None

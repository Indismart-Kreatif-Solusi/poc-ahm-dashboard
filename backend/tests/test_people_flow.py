from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.services.people_flow import load_bucket_flows


def test_load_bucket_flows_excludes_between_ranges_and_cutoff(
    session, zone_factory, camera_factory, detection_factory
):
    first = datetime(2026, 6, 1, tzinfo=ZoneInfo("Asia/Jakarta"))
    day = timedelta(days=1)
    step = timedelta(hours=2)
    last = first + 2 * day
    end = last + timedelta(minutes=90)
    ranges = [(first, first + day), (last, last + day)]
    zone = zone_factory()
    other = zone_factory()
    inactive = zone_factory(is_active=False)
    camera = camera_factory(other)  # Historical detections keep their own zone.

    detection_factory(zone, camera, detected_at=first + step)
    detection_factory(other, camera, detected_at=first + step)
    detection_factory(inactive, camera, detected_at=first + step)
    detection_factory(zone, camera, detected_at=first + day)
    detection_factory(zone, camera, detected_at=last + timedelta(minutes=75), direction="OUT")
    detection_factory(zone, camera, detected_at=end)
    detection_factory(
        zone,
        camera,
        detected_at=first + 2 * step,
        kind="safe_zone_violation",
        direction=None,
        violation_type="restricted_zone",
    )
    session.execute(text("SET LOCAL TIME ZONE 'Asia/Jakarta'"))

    flows = load_bucket_flows(
        session, day_ranges=ranges, end=end, step=step, zone_id=zone.id
    )
    assert flows == {
        datetime(2026, 5, 31, 19, tzinfo=UTC): {zone.id: (1, 0)},
        datetime(2026, 6, 2, 17, tzinfo=UTC): {zone.id: (0, 1)},
    }
    assert all(bucket.tzinfo is UTC for bucket in flows)

    assert load_bucket_flows(session, day_ranges=ranges, end=end, step=None) == {
        datetime(2026, 5, 31, 17, tzinfo=UTC): {zone.id: (1, 0), other.id: (1, 0)},
        datetime(2026, 6, 2, 17, tzinfo=UTC): {zone.id: (0, 1)},
    }

from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, column, func, select, values
from sqlalchemy.orm import Session
from sqlmodel import col

from app.models import Detection, Zone

BucketFlows = dict[datetime, dict[int, tuple[int, int]]]


def load_bucket_flows(
    session: Session,
    *,
    day_ranges: list[tuple[datetime, datetime]],
    end: datetime,
    step: timedelta | None,
    zone_id: int | None = None,
) -> BucketFlows:
    """Read active-zone flows on sorted, disjoint WIB days, excluding ``end``.

    Buckets use UTC keys; ``step=None`` groups each day into one bucket.
    """
    if not day_ranges:
        return {}

    days = values(
        column("day_start", DateTime(timezone=True)),
        column("day_end", DateTime(timezone=True)),
        name="days",
    ).data(day_ranges)
    detected_at = col(Detection.detected_at)
    zone = col(Detection.zone_id)
    origin = days.c.day_start
    bucket_expr = origin if step is None else func.date_bin(step, detected_at, origin)
    active_zone_ids = select(col(Zone.id)).where(col(Zone.is_active).is_(True))
    stmt = (
        select(
            bucket_expr,
            zone,
            func.count().filter(col(Detection.direction) == "IN"),
            func.count().filter(col(Detection.direction) == "OUT"),
        )
        .select_from(Detection)
        .join(days, (detected_at >= origin) & (detected_at < days.c.day_end))
        .where(
            col(Detection.kind) == "people_flow",
            detected_at >= day_ranges[0][0],
            detected_at < end,
            zone.in_(active_zone_ids),
        )
        .group_by(bucket_expr, zone)
    )
    if zone_id is not None:
        stmt = stmt.where(zone == zone_id)

    flows: BucketFlows = {}
    for bucket_start, zone_pk, ins, outs in session.execute(stmt):
        bucket_start = bucket_start.astimezone(UTC)
        bucket = flows.get(bucket_start)
        if bucket is None:
            flows[bucket_start] = bucket = {}
        bucket[zone_pk] = (ins, outs)
    return flows

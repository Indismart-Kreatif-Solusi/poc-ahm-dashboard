from datetime import datetime
from typing import Literal

from typing_extensions import TypedDict

from app.schemas.zones import ZoneReference
from app.services.periods import Granularity


class OccupancyCount(TypedDict):
    count: int


class OccupancyPeak(OccupancyCount):
    at: str


class OccupancyEntries(OccupancyCount):
    change_pct_vs_previous: float | None


class RankedOccupancyZone(TypedDict):
    id: int
    name: str
    utilization_pct: float


class OccupancyThresholdZones(TypedDict):
    threshold_pct: int
    count: int
    total_zones: int
    zones: list[RankedOccupancyZone]


class OccupancyCameraCounts(TypedDict):
    online: int
    total: int


class OccupancySummaryData(TypedDict):
    as_of: str
    current_count: int
    capacity: int
    utilization_pct: float
    change_15m_pct: float | None
    peak: OccupancyPeak | None
    highest_zone: RankedOccupancyZone
    entries: OccupancyEntries
    exits: OccupancyCount
    zones_over_threshold: OccupancyThresholdZones
    cameras: OccupancyCameraCounts


class OccupancyCamera(TypedDict):
    id: int
    code: str
    status: Literal["online", "offline"]


class OccupancyZone(TypedDict):
    zone: ZoneReference
    capacity: int
    current_count: int
    utilization_pct: float
    share_of_total_pct: float
    status: Literal["safe", "warning", "critical"]
    status_label: str
    peak: OccupancyPeak | None
    cameras: list[OccupancyCamera]


class OccupancyZonesMeta(TypedDict):
    as_of: str
    total_current: int
    total_capacity: int


class OccupancyZonesResponse(TypedDict):
    success: Literal[True]
    data: list[OccupancyZone]
    meta: OccupancyZonesMeta


OccupancyBucket = TypedDict(
    "OccupancyBucket",
    {"bucket_start": datetime, "in": int, "out": int, "occupancy": int},
)


class OccupancyTimeseriesData(TypedDict):
    granularity: Granularity
    now: datetime
    series: list[OccupancyBucket]

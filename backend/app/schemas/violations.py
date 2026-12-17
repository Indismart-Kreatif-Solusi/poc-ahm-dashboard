from datetime import datetime
from typing import Literal, NotRequired

from typing_extensions import TypedDict

from app.services.periods import Granularity
from app.services.violations import GroupBy


class ViolationTypeCounts(TypedDict):
    restricted_zone: int
    safety_line: int


class ViolationBucket(TypedDict):
    bucket_start: datetime
    total: int
    by_type: ViolationTypeCounts
    shift: Literal["shift_night"] | None
    entries: NotRequired[int]


class ViolationPeak(TypedDict):
    bucket_start: datetime
    count: int


class RankedViolationZone(TypedDict):
    id: int
    name: str
    count: int


class ViolationTimeseriesSummary(TypedDict):
    last_24h_total: int
    period_total: int
    peak: ViolationPeak | None
    top_zones: list[RankedViolationZone]


class ViolationTimeseriesData(TypedDict):
    granularity: Granularity
    series: list[ViolationBucket]
    summary: ViolationTimeseriesSummary


ViolationType = Literal["restricted_zone", "safety_line"]


class ViolationTypeSummary(TypedDict):
    type: ViolationType
    label: str
    count: int


class ViolationTopZone(RankedViolationZone):
    pct: float


class ViolationTopCamera(TypedDict):
    id: int
    code: str
    zone_name: str
    count: int


class ViolationEntryRate(TypedDict):
    value: float | None
    violations: int
    entries: int


class ViolationSummaryData(TypedDict):
    total: int
    by_type: list[ViolationTypeSummary]
    change_pct_vs_previous: float | None
    previous_label: str
    top_zone: ViolationTopZone | None
    top_camera: ViolationTopCamera | None
    rate_per_1000_entries: ViolationEntryRate


class ViolationBreakdownItem(TypedDict):
    key: ViolationType | int
    label: str
    count: int
    pct: float


class ViolationBreakdownData(TypedDict):
    group_by: GroupBy
    total: int
    items: list[ViolationBreakdownItem]

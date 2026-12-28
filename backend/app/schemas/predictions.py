from datetime import date, datetime
from typing import Literal

from typing_extensions import TypedDict

from app.schemas.area_map import NamedId
from app.schemas.zones import ZoneType


class PredictionPeak(TypedDict):
    count: int
    at: datetime


class PredictionSummaryPeak(PredictionPeak):
    utilization_pct: float


class PredictionThresholdZone(NamedId):
    predicted_utilization_pct: float


class PredictionThresholdZones(TypedDict):
    threshold_pct: int
    count: int
    total_zones: int
    forecasted_zones: int
    zones: list[PredictionThresholdZone]


class PredictionSummaryData(TypedDict):
    date: date
    capacity: int
    predicted_peak: PredictionSummaryPeak | None
    zones_over_threshold: PredictionThresholdZones
    model_version: str
    generated_at: datetime


class PredictionNow(TypedDict):
    at: datetime
    actual: int


class PredictionBucket(TypedDict):
    bucket_start: datetime
    actual: int | None
    predicted: int | None
    lower: int | None
    upper: int | None


class PredictionTimeseriesData(TypedDict):
    capacity: int
    now: PredictionNow | None
    band_pct: int
    series: list[PredictionBucket]


class PredictionZone(NamedId):
    type: ZoneType


class PredictionZoneData(TypedDict):
    zone: PredictionZone
    capacity: int
    current_count: int
    predicted_peak: PredictionPeak | None
    predicted_utilization_pct: float | None
    status: Literal["safe", "warning", "critical"] | None
    status_label: str | None

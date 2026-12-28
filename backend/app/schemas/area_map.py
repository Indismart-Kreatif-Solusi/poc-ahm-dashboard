from datetime import datetime
from typing import Literal

from typing_extensions import TypedDict


class NamedId(TypedDict):
    id: int
    name: str


class FloorPlan(TypedDict):
    image_url: str
    width: int
    height: int


class Polygon(TypedDict):
    type: Literal['polygon']
    points: list[tuple[float, float]]


class MapZone(NamedId):
    current_count: int
    capacity: int
    utilization_pct: float
    status: Literal['safe', 'warning', 'critical']
    shape: Polygon


class Position(TypedDict):
    x: float
    y: float


class MapCamera(TypedDict):
    id: int
    code: str
    zone_id: int
    status: Literal['online', 'offline']
    position: Position


class Thresholds(TypedDict):
    warning_pct: int
    critical_pct: int


class MapData(TypedDict):
    floor: NamedId
    floor_plan: FloorPlan
    updated_at: datetime
    thresholds: Thresholds
    zones: list[MapZone]
    cameras: list[MapCamera]


class MapResponse(TypedDict):
    success: Literal[True]
    data: MapData

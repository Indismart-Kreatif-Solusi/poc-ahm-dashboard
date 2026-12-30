from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator
from typing_extensions import TypedDict

from app.schemas.common import ID_MAX, ID_MIN, IsoDate, StrictModel


class DetectionExportQuery(StrictModel):
    q: str | None = Field(default=None, max_length=100)
    start_date: IsoDate | None = None
    end_date: IsoDate | None = None
    type: Literal["people_flow", "safe_zone_violation"] | None = None
    zone_id: int | None = Field(default=None, ge=ID_MIN, le=ID_MAX)
    camera_id: int | None = Field(default=None, ge=ID_MIN, le=ID_MAX)
    direction: Literal["IN", "OUT"] | None = None
    has_snapshot: bool | None = None
    sort: Literal["-detected_at", "detected_at"] = "-detected_at"

    @field_validator("q")
    @classmethod
    def validate_search(cls, value: str | None) -> str | None:
        if value and "\0" in value:
            raise ValueError("q tidak boleh mengandung NUL")
        return value or None


class DetectionListQuery(DetectionExportQuery):
    page: int = Field(default=1, ge=1, le=2_147_483_647)
    per_page: int = Field(default=10, ge=1, le=100)
    pagination: Literal["cursor"] | None = Field(
        default=None, description="Mode opt-in; jangan dikirim bersama page."
    )
    cursor: str | None = Field(
        default=None, min_length=1, max_length=512,
        description="next_cursor dari halaman sebelumnya; memerlukan pagination=cursor.",
    )


class DetectionListZone(TypedDict):
    id: int
    name: str
    type: Literal["parking", "entry_access", "exit_access"]
    type_label: str


class DetectionListCamera(TypedDict):
    id: int
    code: str
    name: str


class DetectionListItem(TypedDict):
    id: int
    event_code: str
    detected_at: datetime
    type: Literal["people_flow", "safe_zone_violation"]
    type_label: str
    violation_type: Literal["restricted_zone", "safety_line"] | None
    zone: DetectionListZone
    camera: DetectionListCamera
    direction: Literal["IN", "OUT"] | None
    snapshot_url: str | None
    thumbnail_url: str | None


class DetectionListMeta(TypedDict):
    page: int
    per_page: int
    total: int
    total_pages: int


class DetectionCursorMeta(TypedDict):
    per_page: int
    next_cursor: str | None


class DetectionListResponse(TypedDict):
    success: Literal[True]
    data: list[DetectionListItem]
    meta: DetectionListMeta | DetectionCursorMeta

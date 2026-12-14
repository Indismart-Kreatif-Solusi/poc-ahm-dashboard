from typing import Literal

from pydantic import Field, field_validator

from app.schemas.cameras import ZONE_ID_MAX, ZONE_ID_MIN
from app.schemas.common import IsoDate, StrictModel


class DetectionExportQuery(StrictModel):
    q: str | None = Field(default=None, max_length=100)
    start_date: IsoDate | None = None
    end_date: IsoDate | None = None
    type: Literal["people_flow", "safe_zone_violation"] | None = None
    zone_id: int | None = Field(default=None, ge=ZONE_ID_MIN, le=ZONE_ID_MAX)
    camera_id: int | None = Field(default=None, ge=ZONE_ID_MIN, le=ZONE_ID_MAX)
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

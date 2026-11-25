import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ZoneType = Literal["parking", "entry_access", "exit_access"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ZoneWrite(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    type: ZoneType
    capacity: int = Field(ge=1)


class CameraWrite(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    stream_url: str = Field(min_length=1, max_length=500)
    zone_id: int = Field(ge=1)
    is_active: bool = True

    @field_validator("stream_url")
    @classmethod
    def validate_stream_url(cls, value: str) -> str:
        if not re.match(r"^(rtsp|https?)://", value):
            raise ValueError("stream_url harus diawali rtsp://, http://, atau https://")
        return value

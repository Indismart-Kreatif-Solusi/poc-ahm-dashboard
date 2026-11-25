from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ZoneType = Literal["parking", "entry_access", "exit_access"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ZoneWrite(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    type: ZoneType
    capacity: int = Field(ge=1)

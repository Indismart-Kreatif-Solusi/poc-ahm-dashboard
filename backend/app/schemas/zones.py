from typing import Literal

from pydantic import Field, field_validator
from typing_extensions import TypedDict

from app.schemas.common import JsonInteger, StrictModel

ZoneType = Literal["parking", "entry_access", "exit_access"]


class ZoneWrite(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    type: ZoneType
    capacity: JsonInteger = Field(ge=1, le=2_147_483_647)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("nama tidak boleh mengandung NUL")
        return value


class ZoneReference(TypedDict):
    id: int
    name: str
    type: ZoneType
    type_label: str


class ZoneItem(ZoneReference):
    capacity: int


class ZoneListMeta(TypedDict):
    total: int
    total_capacity: int


class ZoneListResponse(TypedDict):
    success: Literal[True]
    data: list[ZoneItem]
    meta: ZoneListMeta
from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict
from pydantic_core import PydanticKnownError

ID_MIN = 1
ID_MAX = 2_147_483_647


def json_integer(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PydanticKnownError(
            "value_error", {"error": ValueError("harus berupa bilangan bulat")}
        )
    return value


JsonInteger = Annotated[int, BeforeValidator(json_integer)]


def _iso_date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError("Tanggal harus berformat YYYY-MM-DD")
    return parsed


IsoDate = Annotated[date, BeforeValidator(_iso_date)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CredentialsModel(BaseModel):
    """Kredensial: password tidak boleh di-strip, spasi adalah bagian nilai."""

    model_config = ConfigDict(extra="forbid")

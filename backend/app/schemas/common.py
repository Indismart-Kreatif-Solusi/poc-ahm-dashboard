from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict
from pydantic_core import PydanticKnownError


def json_integer(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PydanticKnownError(
            "value_error", {"error": ValueError("harus berupa bilangan bulat")}
        )
    return value


JsonInteger = Annotated[int, BeforeValidator(json_integer)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CredentialsModel(BaseModel):
    """Kredensial: password tidak boleh di-strip, spasi adalah bagian nilai."""

    model_config = ConfigDict(extra="forbid")

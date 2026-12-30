import ipaddress
import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, StrictBool, field_validator
from pydantic.json_schema import SkipJsonSchema
from pydantic_core import PydanticKnownError
from typing_extensions import TypedDict

from app.schemas.common import ID_MAX, ID_MIN, JsonInteger, StrictModel
from app.schemas.zones import ZoneType


class CameraEventStreamQuery(StrictModel):
    """Query model for the SSE stream: only the active-day zone filter."""

    zone_id: int | None = Field(default=None, ge=ID_MIN, le=ID_MAX)


class _CameraFields(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    stream_url: str = Field(min_length=1, max_length=500)
    zone_id: JsonInteger = Field(ge=ID_MIN, le=ID_MAX)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("nama tidak boleh mengandung NUL")
        return value

    @field_validator("stream_url", mode="before")
    @classmethod
    def reject_url_controls(cls, value):
        if isinstance(value, str) and any(
            ord(char) <= 32 or ord(char) == 127 for char in value
        ):
            raise ValueError("format stream_url tidak valid")
        return value

    @field_validator("stream_url")
    @classmethod
    def validate_stream_url(cls, value: str) -> str:
        try:
            if any(ord(char) <= 32 or ord(char) == 127 for char in value):
                raise ValueError
            if re.search(r"%(?![0-9a-fA-F]{2})", value):
                raise ValueError
            url = urlsplit(value)
            if (
                not value.startswith(("rtsp://", "http://", "https://"))
                or not url.hostname
            ):
                raise ValueError
            authority = url.netloc.rsplit("@", 1)[-1]
            if authority.startswith("["):
                if not re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", authority):
                    raise ValueError
            elif not re.fullmatch(r"[^:]+(?::[0-9]+)?", authority):
                raise ValueError
            if url.port is not None and url.port == 0:
                raise ValueError
            host = url.hostname
            try:
                ipaddress.ip_address(host)
            except ValueError:
                ascii_host = host.removesuffix(".").encode("idna").decode("ascii")
                if len(ascii_host) > 253 or not all(
                    re.fullmatch(
                        r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label
                    )
                    for label in ascii_host.split(".")
                ):
                    raise ValueError
        except (ValueError, UnicodeError):
            raise ValueError("format stream_url tidak valid") from None
        return value


class CameraWrite(_CameraFields):
    is_active: StrictBool = True


class CameraUpdate(_CameraFields):
    # The default factory represents omission without advertising a schema default.
    is_active: StrictBool | SkipJsonSchema[None] = Field(default_factory=lambda: None)

    @field_validator("is_active", mode="before")
    @classmethod
    def validate_is_active(cls, value: object) -> bool:
        # Check before the union to report invalid input against is_active itself.
        if not isinstance(value, bool):
            raise PydanticKnownError("bool_type")
        return value


class _NamedId(TypedDict):
    id: int
    name: str


class _CameraReference(_NamedId):
    code: str
    status: Literal["online", "offline"]


class _CameraZone(_NamedId):
    type: ZoneType
    type_label: str


class CameraDetail(_CameraReference):
    stream_url: str
    is_active: bool
    last_seen_at: str | None
    zone: _CameraZone


class CameraEventCount(TypedDict):
    camera: _CameraReference
    zone: _NamedId
    event_count: Annotated[int, Field(ge=0)] | None

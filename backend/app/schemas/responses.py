from typing import Generic, Literal, NotRequired, TypeVar

from typing_extensions import TypedDict

_Data = TypeVar("_Data")


class SuccessResponse(TypedDict, Generic[_Data]):
    success: Literal[True]
    data: _Data


class ErrorDetail(TypedDict):
    field: str
    message: str


class ErrorData(TypedDict):
    code: str
    message: str
    details: NotRequired[list[ErrorDetail]]


class ErrorResponse(TypedDict):
    success: Literal[False]
    error: ErrorData

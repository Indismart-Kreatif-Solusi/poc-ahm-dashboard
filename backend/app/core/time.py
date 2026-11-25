from datetime import datetime
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")


def to_wib(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp harus timezone-aware")
    return value.astimezone(WIB)


def iso_wib(value: datetime | None) -> str | None:
    if value is None:
        return None
    return to_wib(value).isoformat(timespec="seconds")

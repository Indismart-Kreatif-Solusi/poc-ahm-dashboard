from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")


def now_utc() -> datetime:
    return datetime.now(UTC)


def to_wib(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp harus timezone-aware")
    return value.astimezone(WIB)


def iso_wib(value: datetime | None) -> str | None:
    if value is None:
        return None
    return to_wib(value).isoformat(timespec="seconds")


def iso_rfc3339(
    value: datetime, *, timespec: Literal["auto", "seconds"] = "seconds"
) -> str:
    """Serialisasi datetime timezone-aware; konversi ke UTC untuk offset sub-menit."""
    offset = value.utcoffset()
    assert offset is not None
    if offset.total_seconds() % 60:
        value = value.astimezone(UTC)
    return value.isoformat(timespec=timespec)


def wib_day(value: datetime) -> date:
    return to_wib(value).date()


def wib_day_bounds(day: date) -> tuple[datetime, datetime]:
    """Batas UTC [start, end) untuk satu hari kalender WIB.

    Gunakan hasilnya sebagai predikat rentang pada kolom ``detected_at``
    supaya index ``ix_detections_*`` tetap terpakai; jangan memakai
    ``date_trunc``/``::date`` yang bergantung pada timezone session DB.
    """
    start = datetime.combine(day, time.min, tzinfo=WIB)
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)

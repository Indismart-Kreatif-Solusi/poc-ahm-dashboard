import csv
from codecs import BOM_UTF8
from collections.abc import Iterable, Iterator
from io import StringIO

_Row = tuple[str, str, str, str, str, str | None, str | None]
_HEADER = ("Waktu", "ID event", "Jenis", "Zona", "Kamera", "Arah", "Snapshot URL")
_FORMULA_MARKERS = ("=", "+", "-", "@", "＝", "＋", "－", "＠")


def _spreadsheet_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(_FORMULA_MARKERS):
        return f"Teks: {value}"
    return value


def _encoded_records(rows: Iterable[_Row]) -> Iterator[bytes]:
    yield BOM_UTF8
    with StringIO(newline="") as record:
        writer = csv.writer(record, delimiter=",", lineterminator="\r\n", quoting=csv.QUOTE_ALL)
        writer.writerow(_HEADER)
        yield record.getvalue().encode("utf-8")
        for timestamp, event_code, kind, zone, camera, direction, snapshot in rows:
            record.seek(0)
            record.truncate()
            writer.writerow(
                (timestamp, event_code, kind, _spreadsheet_text(zone), _spreadsheet_text(camera), direction, snapshot)
            )
            yield record.getvalue().encode("utf-8")


def iter_csv_chunks(rows: Iterable[_Row], *, chunk_bytes: int) -> Iterator[bytes]:
    """Serialize CSV lazily, buffering at most one record plus one chunk."""
    if chunk_bytes <= 0:
        raise ValueError("chunk_bytes must be positive")

    pending = bytearray()
    for record in _encoded_records(rows):
        offset = 0
        needed = chunk_bytes - len(pending)
        while len(record) - offset >= needed:
            end = offset + needed
            if pending:
                pending.extend(memoryview(record)[offset:end])
                yield bytes(pending)
                pending.clear()
            else:
                yield record[offset:end]
            offset = end
            needed = chunk_bytes
        if offset == 0:
            pending.extend(record)
        elif offset < len(record):
            pending.extend(memoryview(record)[offset:])
    if pending:
        yield bytes(pending)

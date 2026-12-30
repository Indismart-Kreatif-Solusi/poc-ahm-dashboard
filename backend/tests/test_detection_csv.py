import csv
from codecs import BOM_UTF8
from collections.abc import Iterator
from io import StringIO

import pytest

from app.services.detection_csv import iter_csv_chunks

_HEADER = BOM_UTF8 + b'"Waktu","ID event","Jenis","Zona","Kamera","Arah","Snapshot URL"\r\n'


@pytest.mark.parametrize("chunk_bytes", [1, 2, 3, 17, 512])
def test_csv_encoding_and_rows(chunk_bytes: int) -> None:
    rows = [
        (
            "2026-06-03T14:05:06+07:00",
            "CE-123",
            "Crossing",
            'Zona "A", timur\r\nlantai Ⅱ',
            "Kamera é, 01",
            "IN",
            "https://media.example/snapshot.jpg",
        ),
        ("2026-06-03T14:05:07+07:00", "SZ-124", "Stopped", "Zona B", "Kamera 02", None, None),
    ]
    chunks = list(iter_csv_chunks(iter(rows), chunk_bytes=chunk_bytes))
    assert all(isinstance(chunk, bytes) and 0 < len(chunk) <= chunk_bytes for chunk in chunks)
    data = b"".join(chunks)
    assert data == _HEADER + (
        '"2026-06-03T14:05:06+07:00","CE-123","Crossing","Zona ""A"", timur\r\nlantai Ⅱ",'
        '"Kamera é, 01","IN","https://media.example/snapshot.jpg"\r\n'
        '"2026-06-03T14:05:07+07:00","SZ-124","Stopped","Zona B","Kamera 02","",""\r\n'
    ).encode()
    parsed = list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))
    assert parsed == [
        ["Waktu", "ID event", "Jenis", "Zona", "Kamera", "Arah", "Snapshot URL"],
        list(rows[0]),
        ["2026-06-03T14:05:07+07:00", "SZ-124", "Stopped", "Zona B", "Kamera 02", "", ""],
    ]


def test_csv_header_only() -> None:
    assert b"".join(iter_csv_chunks((), chunk_bytes=17)) == _HEADER


@pytest.mark.parametrize(
    ("name", "prefix"),
    [
        ("=1+1", "Teks: "),
        (" +1", "Teks: "),
        ("\u00a0-1", "Teks: "),
        (" \t@name", "Teks: "),
        ("\u3000＝1", "Teks: "),
        ("＋1", "Teks: "),
        ("－1", "Teks: "),
        (" ＠name", "Teks: "),
        ("\tKamera", "Teks: "),
        ("\rKamera", "Teks: "),
        ("\nKamera", "Teks: "),
        (" \tKamera", ""),
        (" Lantai - 1 ", ""),
        ("", ""),
    ],
)
def test_csv_spreadsheet_text(name: str, prefix: str) -> None:
    row = ("waktu", "CE-1", "jenis", name, name, None, "=snapshot")
    data = b"".join(iter_csv_chunks((row,), chunk_bytes=23))
    parsed = list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))
    assert parsed[1:] == [["waktu", "CE-1", "jenis", prefix + name, prefix + name, "", "=snapshot"]]


def test_csv_never_drains_the_source_before_first_chunk() -> None:
    can_advance = False
    first_row = ("first", "CE-1", "jenis", "zona", "é" * 400, None, None)
    second_row = ("second", "CE-2", "jenis", "zona", "kamera", None, None)

    def rows() -> Iterator[tuple[str, str, str, str, str, None, None]]:
        yield first_row
        assert can_advance, "source advanced before first record bytes reached the consumer"
        yield second_row

    chunks = iter_csv_chunks(rows(), chunk_bytes=80)
    prefix = b""
    while len(prefix) < len(_HEADER) + len(b'"first",'):
        chunk = next(chunks)
        assert 0 < len(chunk) <= 80
        prefix += chunk
    assert prefix.startswith(_HEADER + b'"first",')

    can_advance = True
    data = prefix + b"".join(chunks)
    parsed = list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))
    assert parsed[1:] == [
        ["first", "CE-1", "jenis", "zona", "é" * 400, "", ""],
        ["second", "CE-2", "jenis", "zona", "kamera", "", ""],
    ]


@pytest.mark.parametrize("chunk_bytes", [0, -1])
def test_csv_rejects_nonpositive_chunks(chunk_bytes: int) -> None:
    with pytest.raises(ValueError):
        next(iter_csv_chunks((), chunk_bytes=chunk_bytes))

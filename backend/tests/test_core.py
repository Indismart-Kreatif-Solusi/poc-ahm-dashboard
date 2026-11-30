import json
from datetime import UTC, date, datetime

import pytest
from starlette.responses import JSONResponse

from app.core.envelope import ok
from app.core.errors import error_json
from app.core.time import iso_wib, to_wib, wib_day, wib_day_bounds


def _json_body(response: JSONResponse) -> dict:
    body = response.body
    assert isinstance(body, bytes)
    return json.loads(body)


def test_ok_omits_meta_when_not_given():
    assert ok([1, 2]) == {"success": True, "data": [1, 2]}


def test_ok_includes_meta_when_given():
    assert ok([], {"total": 0}) == {
        "success": True,
        "data": [],
        "meta": {"total": 0},
    }


def test_error_json_omits_empty_details():
    response = error_json(404, "NOT_FOUND", "Tidak ada")
    assert response.status_code == 404
    assert _json_body(response) == {
        "success": False,
        "error": {"code": "NOT_FOUND", "message": "Tidak ada"},
    }


def test_error_json_includes_details():
    details = [{"field": "name", "message": "wajib diisi"}]
    response = error_json(400, "VALIDATION_ERROR", "Input tidak valid", details)
    assert _json_body(response)["error"]["details"] == details


def test_iso_wib_returns_none_for_none():
    assert iso_wib(None) is None


def test_iso_wib_converts_utc_to_wib():
    value = datetime(2026, 11, 25, 3, 4, 5, tzinfo=UTC)
    assert iso_wib(value) == "2026-11-25T10:04:05+07:00"


def test_iso_wib_drops_microseconds():
    value = datetime(2026, 11, 25, 3, 4, 5, 123456, tzinfo=UTC)
    assert iso_wib(value) == "2026-11-25T10:04:05+07:00"


def test_to_wib_rejects_naive_datetime():
    with pytest.raises(ValueError, match="timezone-aware"):
        to_wib(datetime(2026, 1, 1))


def test_wib_day_bounds_are_utc_half_open_range():
    start, end = wib_day_bounds(date(2026, 11, 25))

    assert start == datetime(2026, 11, 24, 17, 0, tzinfo=UTC)
    assert end == datetime(2026, 11, 25, 17, 0, tzinfo=UTC)


def test_wib_day_uses_jakarta_date():
    assert wib_day(datetime(2026, 11, 24, 16, 59, tzinfo=UTC)) == date(2026, 11, 24)
    assert wib_day(datetime(2026, 11, 24, 17, 0, tzinfo=UTC)) == date(2026, 11, 25)

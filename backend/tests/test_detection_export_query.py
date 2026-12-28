"""Export projection and cursor behavior against disposable PostgreSQL."""

import re
from datetime import date, datetime, timedelta
from tempfile import TemporaryFile

import pytest
from psycopg import Connection
from pydantic import ValidationError
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Detection
from app.schemas import detections as schemas
from app.services import detections as service

_AS_OF = datetime.fromisoformat("2026-11-15T17:35:02.123457+00:00")
_EVENT_TIME = datetime.fromisoformat("2026-11-16T00:10:00+07:00")
_MEDIA = "https://media.example.test/snapshots"


def test_export_rows_match_d1_filters_and_order(session, zone_factory, camera_factory, detection_factory):
    old_zone = zone_factory(name="Ramp Masuk", is_active=False)
    current_zone = zone_factory(name="Area Keluar")
    moved_camera = camera_factory(current_zone, name="CAM%_ Barat", is_active=False)
    other_camera = camera_factory(current_zone, name="CAMXX Barat")
    flow = detection_factory(
        old_zone, moved_camera, detected_at=_EVENT_TIME, direction="OUT",
    )
    violation = detection_factory(
        old_zone, moved_camera, detected_at=_EVENT_TIME, kind="safe_zone_violation", direction=None,
        violation_type="safety_line", thumbnail_key="violation-thumb.jpg",
    )
    with_snapshot = detection_factory(
        old_zone, moved_camera, detected_at=_EVENT_TIME, kind="safe_zone_violation", direction=None,
        violation_type="safety_line", snapshot_key="snapshot.jpg",
    )
    other = detection_factory(current_zone, other_camera, detected_at=_EVENT_TIME)
    before_cutoff = detection_factory(
        current_zone, other_camera, detected_at=_AS_OF - timedelta(microseconds=1),
    )
    detection_factory(current_zone, other_camera, detected_at=_AS_OF)
    oldest_time = datetime.fromisoformat("2026-08-20T00:00:00+07:00")
    oldest = detection_factory(current_zone, other_camera, detected_at=oldest_time)
    detection_factory(current_zone, other_camera, detected_at=oldest_time - timedelta(microseconds=1))

    all_today = [flow.id, violation.id, with_snapshot.id, other.id, before_cutoff.id]
    cases = [
        ({}, all_today),
        ({"q": "cam%_"}, [flow.id, violation.id, with_snapshot.id]),
        ({"q": f" cE-{flow.id} "}, [flow.id]),
        ({"q": str(violation.id)}, [violation.id]),
        ({"q": f"CE-{violation.id}"}, []),
        ({"zone_id": old_zone.id}, [flow.id, violation.id, with_snapshot.id]),
        ({"camera_id": moved_camera.id}, [flow.id, violation.id, with_snapshot.id]),
        ({"has_snapshot": False}, [flow.id, violation.id, other.id, before_cutoff.id]),
        ({"has_snapshot": True}, [with_snapshot.id]),
        ({"type": "safe_zone_violation"}, [violation.id, with_snapshot.id]),
        ({"direction": "IN"}, [other.id, before_cutoff.id]),
        ({
            "zone_id": old_zone.id, "camera_id": moved_camera.id, "type": "people_flow",
            "direction": "OUT", "q": "cam%_", "has_snapshot": False,
        }, [flow.id]),
        ({"start_date": "2026-08-20", "end_date": "2026-11-17"}, [oldest.id, *all_today]),
    ]
    for filters, ascending_ids in cases:
        for sort in ("detected_at", "-detected_at"):
            params = {**filters, "sort": sort}
            query = schemas.DetectionExportQuery.model_validate(params)
            with service.open_export_rows(
                session, query, bounds=service.detection_date_bounds(query, _AS_OF), media_base_url=_MEDIA, batch_rows=2,
            ) as (start, end, rows):
                exported = list(rows)
            selected_dates = (date(2026, 8, 20), date(2026, 11, 17)) if filters.get("start_date") else (
                date(2026, 11, 16), date(2026, 11, 16)
            )
            assert (start, end) == selected_dates

            listed = []
            page = 1
            while True:
                list_query = schemas.DetectionListQuery.model_validate({**params, "page": page, "per_page": 2})
                items, meta = service.list_detections(session, list_query, as_of=_AS_OF, media_base_url=_MEDIA)
                listed.extend(items)
                if page >= meta["total_pages"]:
                    break
                page += 1

            assert [item["id"] for item in listed] == (
                ascending_ids if sort == "detected_at" else ascending_ids[::-1]
            ), params
            assert exported == [
                (item["detected_at"], item["event_code"], item["type_label"], item["zone"]["name"],
                 item["camera"]["name"], item["direction"], item["snapshot_url"])
                for item in listed
            ], params
            if not filters and sort == "detected_at":
                assert type(exported[0]) is tuple
                assert exported[:3] == [
                    ("2026-11-16T00:10:00+07:00", f"CE-{flow.id}", "Arus orang", "Ramp Masuk",
                     "CAM%_ Barat", "OUT", None),
                    ("2026-11-16T00:10:00+07:00", f"SZ-{violation.id}", "Pelanggaran safe zone", "Ramp Masuk",
                     "CAM%_ Barat", None, None),
                    ("2026-11-16T00:10:00+07:00", f"SZ-{with_snapshot.id}", "Pelanggaran safe zone", "Ramp Masuk",
                     "CAM%_ Barat", None, f"{_MEDIA}/snapshot.jpg"),
                ]


@pytest.mark.parametrize(("params", "status", "code", "field"), [
    ({"start_date": "2026-11-16"}, 400, "VALIDATION_ERROR", "end_date"),
    ({"end_date": "2026-11-16"}, 400, "VALIDATION_ERROR", "start_date"),
    ({"start_date": "2026-08-19", "end_date": "2026-11-17"}, 400, "VALIDATION_ERROR", "end_date"),
    ({"zone_id": 2_147_483_647}, 404, "NOT_FOUND", None),
    ({"camera_id": 2_147_483_647}, 404, "NOT_FOUND", None),
])
def test_export_rejects_invalid_bounds_and_missing_masters(session, params, status, code, field):
    query = schemas.DetectionExportQuery.model_validate(params)
    with (
        pytest.raises(AppError) as error,
        service.open_export_rows(
            session, query, bounds=service.detection_date_bounds(query, _AS_OF), media_base_url=_MEDIA, batch_rows=2,
        ),
    ):
        pytest.fail("An invalid query must not yield an export")
    assert (error.value.status_code, error.value.code) == (status, code)
    if field is not None:
        assert {detail["field"] for detail in (error.value.details or [])} == {field}


@pytest.mark.parametrize("field", ["page", "per_page"])
def test_export_query_rejects_pagination(field):
    with pytest.raises(ValidationError) as error:
        schemas.DetectionExportQuery.model_validate({field: 1})
    assert error.value.errors()[0]["loc"] == (field,)
    assert error.value.errors()[0]["type"] == "extra_forbidden"


def test_export_fetches_multiple_batches_on_a_postgresql_cursor(session: Session, zone_factory, camera_factory):
    zone = zone_factory()
    camera = camera_factory(zone)
    size = 5_003
    batch_rows = 512
    session.execute(insert(Detection), [
        {"kind": "people_flow", "detected_at": _EVENT_TIME, "zone_id": zone.id,
         "camera_id": camera.id, "direction": "IN"}
        for _ in range(size)
    ])
    query = schemas.DetectionExportQuery()
    bounds = service.detection_date_bounds(query, _AS_OF)
    driver = session.connection().connection.driver_connection
    assert isinstance(driver, Connection)
    cursors = text("SELECT name FROM pg_cursors")
    assert session.execute(cursors).first() is None

    with TemporaryFile() as trace:
        driver.pgconn.trace(trace.fileno())
        try:
            with service.open_export_rows(
                session, query, bounds=bounds, media_base_url=_MEDIA, batch_rows=batch_rows,
            ) as (_, _, rows):
                assert session.execute(cursors).one().name
                ids = [int(row[1].removeprefix("CE-")) for row in rows]
            assert session.execute(cursors).first() is None
        finally:
            driver.pgconn.untrace()
        trace.seek(0)
        protocol = trace.read()

    assert len(ids) == len(set(ids)) == size
    assert ids == sorted(ids, reverse=True)
    assert b"DECLARE " in protocol
    fetches = re.findall(rb"FETCH FORWARD (\d+|ALL) FROM", protocol)
    assert fetches.count(str(batch_rows).encode()) > 1
    assert all(amount != b"ALL" and 0 < int(amount) <= batch_rows for amount in fetches)

    with pytest.raises(InterruptedError), service.open_export_rows(
        session, query, bounds=bounds, media_base_url=_MEDIA, batch_rows=batch_rows,
    ) as (_, _, rows):
        assert session.execute(cursors).one().name
        assert next(rows)[1] == f"CE-{ids[0]}"
        raise InterruptedError
    assert session.execute(cursors).first() is None

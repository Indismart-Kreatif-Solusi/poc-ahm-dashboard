import hmac
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime
from hashlib import sha256
from itertools import islice
from re import fullmatch

import jwt
from pydantic import AwareDatetime, BaseModel, ValidationError
from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    and_,
    event,
    func,
    literal,
    or_,
    select,
    tuple_,
)
from sqlalchemy.orm import Session
from sqlmodel import col

from app.config import settings
from app.core.errors import AppError
from app.core.time import iso_rfc3339, to_wib, wib_day, wib_day_bounds
from app.models import Camera, Detection, Zone
from app.schemas.detections import DetectionExportQuery, DetectionListQuery
from app.services.master import zone_type_label
from app.services.periods import period_bounds

_EVENT_LABELS = {
    "people_flow": ("CE", "Arus orang"),
    "safe_zone_violation": ("SZ", "Pelanggaran safe zone"),
}
_CAMERA_JOIN = col(Camera.id) == col(Detection.camera_id)
_ITEM_COLUMNS = (
    col(Detection.id), col(Detection.kind), col(Detection.detected_at), col(Detection.violation_type),
    col(Detection.zone_id), col(Zone.name).label("zone_name"), col(Zone.type).label("zone_type"),
    col(Detection.camera_id), col(Camera.code), col(Camera.name).label("camera_name"),
    col(Detection.direction), col(Detection.snapshot_key), col(Detection.thumbnail_key),
)
_ExportRow = tuple[str, str, str, str, str, str | None, str | None]
_CURSOR_ALGORITHM = "HS256"


class _DetectionCursor(BaseModel):
    as_of: AwareDatetime
    detected_at: AwareDatetime
    id: int
    scope: str


def detection_date_bounds(query: DetectionExportQuery, as_of: datetime) -> tuple[datetime, datetime]:
    start, end = query.start_date, query.end_date
    if start is None and end is None:
        return period_bounds("today", None, None, as_of=as_of, clamp_end_to_as_of=True)
    if start is None or end is None:
        field = "start_date" if start is None else "end_date"
        message = "start_date dan end_date harus dikirim bersama"
        raise AppError(400, "VALIDATION_ERROR", message, [{"field": field, "message": message}])
    return period_bounds("custom", start, end, as_of=as_of, clamp_end_to_as_of=True)


def _search_filter(q: str) -> ColumnElement[bool]:
    name_match = col(Camera.name).icontains(q, autoescape=True)
    match = fullmatch(r"(?:(CE|SZ)-)?([0-9]+)", q.upper())
    if match is None:
        return name_match
    prefix, digits = match.groups()
    event_id = int(digits)
    if not 1 <= event_id <= 2**63 - 1:
        return name_match
    id_match: ColumnElement[bool] = col(Detection.id) == event_id
    if prefix is not None:
        kind = "people_flow" if prefix == "CE" else "safe_zone_violation"
        id_match = and_(id_match, col(Detection.kind) == kind)
    return or_(name_match, id_match)


def _event_code(prefix: str, event_id: int) -> str:
    return f"{prefix}-{event_id}"


def _timestamp(value: datetime) -> str:
    return iso_rfc3339(to_wib(value), timespec="auto")


def _media_url(base: str, key: str | None) -> str | None:
    return f"{base}/{key}" if key is not None else None


def _item(row: Row, media_base_url: str) -> dict:
    prefix, label = _EVENT_LABELS[row.kind]
    return {
        "id": row.id,
        "event_code": _event_code(prefix, row.id),
        "detected_at": _timestamp(row.detected_at),
        "type": row.kind,
        "type_label": label,
        "violation_type": row.violation_type,
        "zone": {
            "id": row.zone_id,
            "name": row.zone_name,
            "type": row.zone_type,
            "type_label": zone_type_label(row.zone_type),
        },
        "camera": {"id": row.camera_id, "code": row.code, "name": row.camera_name},
        "direction": row.direction,
        "snapshot_url": _media_url(media_base_url, row.snapshot_key),
        "thumbnail_url": _media_url(media_base_url, row.thumbnail_key),
    }


def _filters(
    session: Session,
    query: DetectionExportQuery,
    start: datetime | None,
    end: datetime,
    before_sql: Callable[[], None] | None = None,
) -> list[ColumnElement[bool]]:
    detected_at = col(Detection.detected_at)
    filters: list[ColumnElement[bool]] = [detected_at < end]
    if start is not None:
        filters.append(detected_at >= start)
    if query.zone_id is not None:
        if before_sql is not None:
            before_sql()
        if session.scalar(select(col(Zone.id)).where(col(Zone.id) == query.zone_id)) is None:
            raise AppError(404, "NOT_FOUND", "Zona tidak ditemukan")
        filters.append(col(Detection.zone_id) == query.zone_id)
    if query.camera_id is not None:
        if before_sql is not None:
            before_sql()
        if session.scalar(select(col(Camera.id)).where(col(Camera.id) == query.camera_id)) is None:
            raise AppError(404, "NOT_FOUND", "Kamera tidak ditemukan")
        filters.append(col(Detection.camera_id) == query.camera_id)
    if query.type is not None:
        filters.append(col(Detection.kind) == query.type)
    if query.direction is not None:
        filters.append(col(Detection.direction) == query.direction)
    if query.has_snapshot is not None:
        key = col(Detection.snapshot_key)
        filters.append(key.is_not(None) if query.has_snapshot else key.is_(None))

    if query.q is not None:
        filters.append(_search_filter(query.q))
    return filters


def _list_filters(
    session: Session, query: DetectionListQuery, as_of: datetime, anchor: datetime | None = None
) -> list[ColumnElement[bool]]:
    """Filters for a list. Without dates it covers the WIB day of ``anchor``, or
    else of the newest match, so the latest event stays visible after midnight."""
    start, end = detection_date_bounds(query, as_of)
    if query.start_date is not None:
        return _filters(session, query, start, end)
    detected_at = col(Detection.detected_at)
    filters = _filters(session, query, None, end)
    if anchor is None:
        newest = select(detected_at).select_from(Detection)
        if query.q is not None:
            newest = newest.join(Camera, _CAMERA_JOIN)
        anchor = session.scalar(newest.where(*filters).order_by(detected_at.desc()).limit(1))
    if anchor is not None:
        start, day_end = wib_day_bounds(wib_day(anchor))
        end = min(day_end, end)
    return [*filters, detected_at >= start, detected_at < end]


def _ordered_rows(
    statement: Select, query: DetectionExportQuery, filters: list[ColumnElement[bool]]
) -> Select:
    detected_at = col(Detection.detected_at)
    event_id = col(Detection.id)
    order = (detected_at.desc(), event_id.desc()) if query.sort == "-detected_at" else (detected_at, event_id)
    return (
        statement.select_from(Detection)
        .join(Zone, col(Zone.id) == col(Detection.zone_id))
        .join(Camera, _CAMERA_JOIN)
        .where(*filters)
        .order_by(*order)
    )


def _detection_rows(query: DetectionListQuery, filters: list[ColumnElement[bool]]) -> Select:
    return _ordered_rows(select(*_ITEM_COLUMNS), query, filters)


def items_by_ids(
    session: Session, ids: Sequence[int], *, start: datetime, end: datetime, media_base_url: str
) -> list[dict]:
    """D1 items for ``ids`` detected in ``[start, end)``, oldest first."""
    if not ids:
        return []
    query = DetectionExportQuery(sort="detected_at")
    filters = [*_filters(session, query, start, end), col(Detection.id).in_(ids)]
    rows = session.execute(_ordered_rows(select(*_ITEM_COLUMNS), query, filters))
    return [_item(row, media_base_url) for row in rows]


def _read_cursor(token: str, signing_key: bytes, scope: str) -> _DetectionCursor:
    try:
        claims = jwt.decode(token, signing_key, algorithms=[_CURSOR_ALGORITHM])
        cursor = _DetectionCursor.model_validate(claims)
        if cursor.scope == scope:
            return cursor
    except (jwt.InvalidTokenError, ValidationError):
        pass
    message = "Cursor tidak valid atau tidak cocok dengan filter dan urutan"
    raise AppError(400, "VALIDATION_ERROR", message, [{"field": "cursor", "message": message}])


def _list_cursor(
    session: Session, query: DetectionListQuery, *, as_of: datetime, media_base_url: str
) -> tuple[list[dict], dict]:
    query_json = query.model_dump_json(exclude={"page", "per_page", "pagination", "cursor"})
    scope = sha256(query_json.encode()).hexdigest()
    # Use a separate, versioned signing key so a cursor is never a bearer token.
    signing_key = hmac.digest(settings.JWT_SECRET.encode(), b"ahm:d1:cursor:v1", "sha256")
    cursor = _read_cursor(query.cursor, signing_key, scope) if query.cursor is not None else None
    if cursor is not None:
        as_of = cursor.as_of
    filters = _list_filters(session, query, as_of, cursor.detected_at if cursor is not None else None)
    if cursor is not None:
        key = tuple_(col(Detection.detected_at), col(Detection.id))
        boundary = tuple_(literal(cursor.detected_at), literal(cursor.id))
        filters.append(key < boundary if query.sort == "-detected_at" else key > boundary)

    rows = session.execute(_detection_rows(query, filters).limit(query.per_page + 1)).all()
    next_cursor = None
    if len(rows) > query.per_page:
        last = rows[query.per_page - 1]
        # JSON serialization can truncate seconds in historical UTC offsets.
        payload = _DetectionCursor(
            as_of=as_of.astimezone(UTC),
            detected_at=last.detected_at.astimezone(UTC),
            id=last.id,
            scope=scope,
        )
        next_cursor = jwt.encode(payload.model_dump(mode="json"), signing_key, algorithm=_CURSOR_ALGORITHM)
    return (
        [_item(row, media_base_url) for row in islice(rows, query.per_page)],
        {"per_page": query.per_page, "next_cursor": next_cursor},
    )


def list_detections(
    session: Session, query: DetectionListQuery, *, as_of: datetime, media_base_url: str
) -> tuple[list[dict], dict]:
    if query.pagination == "cursor":
        return _list_cursor(session, query, as_of=as_of, media_base_url=media_base_url)

    filters = _list_filters(session, query, as_of)
    count = select(func.count()).select_from(Detection)
    if query.q is not None:
        count = count.join(Camera, _CAMERA_JOIN)
    total = session.execute(count.where(*filters)).scalar_one()
    meta = {
        "page": query.page,
        "per_page": query.per_page,
        "total": total,
        "total_pages": (total + query.per_page - 1) // query.per_page,
    }
    offset = (query.page - 1) * query.per_page
    if offset >= total:
        return [], meta

    page = _detection_rows(query, filters).offset(offset).limit(query.per_page)
    return [_item(row, media_base_url) for row in session.execute(page)], meta


def _export_row(row: Row, media_base_url: str) -> _ExportRow:
    prefix, label = _EVENT_LABELS[row.kind]
    return (
        _timestamp(row.detected_at),
        _event_code(prefix, row.id),
        label,
        row.zone_name,
        row.camera_name,
        row.direction,
        _media_url(media_base_url, row.snapshot_key),
    )


@contextmanager
def open_export_rows(
    session: Session,
    query: DetectionExportQuery,
    *,
    bounds: tuple[datetime, datetime],
    media_base_url: str,
    batch_rows: int,
    before_sql: Callable[[], None] | None = None,
) -> Iterator[tuple[date, date, Iterator[_ExportRow]]]:
    """Stream rows within the caller's repeatable-read transaction."""
    start, end = bounds
    filters = _filters(session, query, start, end, before_sql)
    start_date = query.start_date or wib_day(start)
    end_date = query.end_date or start_date
    statement = _ordered_rows(
        select(
            col(Detection.id), col(Detection.kind), col(Detection.detected_at),
            col(Zone.name).label("zone_name"), col(Camera.name).label("camera_name"),
            col(Detection.direction), col(Detection.snapshot_key),
        ),
        query,
        filters,
    )
    statement = statement.execution_options(yield_per=batch_rows)
    if before_sql is None:
        result = session.execute(statement)
    else:
        def check_initial_fetch(*_args: object) -> None:
            before_sql()

        before_sql()
        connection = session.connection()
        # SQLAlchemy fetches one row inside execute(), immediately after DECLARE.
        event.listen(connection, "after_cursor_execute", check_initial_fetch)
        try:
            before_sql()
            result = session.execute(statement)
        finally:
            event.remove(connection, "after_cursor_execute", check_initial_fetch)

    def checked_rows() -> Iterator[_ExportRow]:
        iterator = iter(result)
        while True:
            if before_sql is not None:
                before_sql()
            row = next(iterator, None)
            if row is None:
                return
            yield _export_row(row, media_base_url)

    with closing(result):
        yield start_date, end_date, checked_rows()

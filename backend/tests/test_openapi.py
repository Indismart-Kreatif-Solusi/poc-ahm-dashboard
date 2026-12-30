import pytest
from fastapi.openapi.utils import get_openapi
from fastapi.testclient import TestClient

from app.main import _App, app

_VALIDATION_SCHEMA = {
    "type": "object",
    "required": ["success", "error"],
    "properties": {
        "success": {"type": "boolean", "const": False},
        "error": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": {"type": "string", "const": "VALIDATION_ERROR"},
                "message": {"type": "string"},
                "details": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["field", "message"],
                        "properties": {
                            "field": {"type": "string"},
                            "message": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
}

_LOGIN = "/api/v1/auth/login"
_REFRESH = "/api/v1/auth/refresh"
_CAMERA_EVENTS = "/api/v1/cameras/event-counts"
_STREAM = "/api/v1/cameras/event-counts/stream"
_CAMERA = "/api/v1/cameras/{camera_id}"
_ME = "/api/v1/auth/me"
_LOGOUT = "/api/v1/auth/logout"
_DETECTIONS = "/api/v1/detections"
_DETECTION_EXPORT = "/api/v1/detections/export"
_MAP = "/api/v1/map"
_V2 = "/api/v1/violations/timeseries"


def test_public_openapi_documents_request_validation():
    client = TestClient(app)
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    refs = set()
    for path, method in ((_LOGIN, "post"), (_STREAM, "get"), (_CAMERA, "put"), (_DETECTIONS, "get"), (_MAP, "get")):
        responses = spec["paths"][path][method]["responses"]
        assert "422" not in responses, path
        assert "4XX" not in responses, path
        refs.add(responses["400"]["content"]["application/json"]["schema"]["$ref"])

    (ref,) = refs
    prefix = "#/components/schemas/"
    assert ref.startswith(prefix)
    validation = spec["components"]["schemas"][ref.removeprefix(prefix)]
    assert validation == _VALIDATION_SCHEMA
    assert validation["properties"]["success"]["const"] is False
    assert client.get("/openapi.json").json() == spec


def test_openapi_preserves_security_and_success_metadata():
    spec = TestClient(app).get("/openapi.json").json()
    stock = get_openapi(
        title=app.title,
        version=app.version,
        openapi_version=app.openapi_version,
        routes=app.routes,
    )
    assert spec["info"] == stock["info"]
    assert spec["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }
    for path, method in ((_CAMERA, "put"), (_STREAM, "get"), (_ME, "get"), (_DETECTIONS, "get")):
        assert spec["paths"][path][method]["security"] == [{"HTTPBearer": []}]

    assert "400" not in spec["paths"][_ME]["get"]["responses"]
    assert "400" not in spec["paths"]["/health"]["get"]["responses"]
    assert "content" not in spec["paths"][_LOGOUT]["post"]["responses"]["204"]


def _resolved(spec, schema):
    if "$ref" not in schema:
        return schema
    return spec["components"]["schemas"][schema["$ref"].split("/")[-1]]


def _json_schema(spec, operation, status="200"):
    return _resolved(spec, operation["responses"][status]["content"]["application/json"]["schema"])


def _get_data_schema(spec, path):
    schema = _json_schema(spec, spec["paths"][f"/api/v1{path}"]["get"])
    return _resolved(spec, schema["properties"]["data"])


def test_openapi_c3_status_is_optional_boolean_and_stream_is_sse():
    spec = TestClient(app).get("/openapi.json").json()
    paths = spec["paths"]
    edit = paths[_CAMERA]["put"]
    body = _resolved(spec, edit["requestBody"]["content"]["application/json"]["schema"])
    assert {"name", "zone_id", "stream_url"} <= set(body["required"])
    assert "is_active" not in body["required"]
    assert body["properties"]["is_active"]["type"] == "boolean"
    assert "default" not in body["properties"]["is_active"]
    assert {"400", "401", "403", "404", "409"} <= edit["responses"].keys()

    events = paths[_CAMERA_EVENTS]["get"]
    counts = _json_schema(spec, events)["properties"]["data"]
    row = _resolved(spec, counts["items"])
    assert {"camera", "zone", "event_count"} <= set(row["required"])
    assert row["properties"]["event_count"]["type"] == "integer"
    assert row["properties"]["event_count"]["minimum"] == 0
    assert "404" in events["responses"]

    stream = paths[_STREAM]["get"]
    assert set(stream["responses"]["200"]["content"]) == {"text/event-stream"}
    for status in ("400", "401", "404", "429", "503"):
        assert {"success", "error"} <= set(_json_schema(spec, stream, status)["required"])


def test_openapi_auth_pairs_and_unavailable_are_documented():
    spec = TestClient(app).get("/openapi.json").json()
    paths = spec["paths"]
    tokens = {"access_token", "refresh_token", "token_type", "expires_in"}
    for path, extra, errors in (
        (_LOGIN, {"user"}, {"400", "401", "423", "503"}),
        (_REFRESH, set(), {"400", "401", "503"}),
    ):
        operation = paths[path]["post"]
        data = _resolved(spec, _json_schema(spec, operation)["properties"]["data"])
        assert set(data["required"]) == tokens | extra
        assert errors <= operation["responses"].keys()

    logout = paths[_LOGOUT]["post"]
    assert {"400", "401", "503"} <= logout["responses"].keys()
    assert "content" not in logout["responses"]["204"]
    health = paths["/health"]["get"]
    assert set(_json_schema(spec, health)["required"]) == {"status"}
    assert {"status", "success", "error"} <= set(_json_schema(spec, health, "503")["required"])


def test_openapi_d1_preserves_numbered_pagination_and_describes_opt_in_cursor():
    spec = TestClient(app).get("/openapi.json").json()
    operation = spec["paths"][_DETECTIONS]["get"]
    params = {param["name"]: param for param in operation["parameters"]}
    for field in ("page", "per_page", "pagination", "cursor"):
        assert params[field]["in"] == "query"
        assert params[field]["required"] is False

    assert params["page"]["schema"]["default"] == 1
    per_page = params["per_page"]["schema"]
    assert (per_page["default"], per_page["minimum"], per_page["maximum"]) == (10, 1, 100)
    mode, cursor = (params[field]["schema"] for field in ("pagination", "cursor"))
    assert mode.get("default") is None and cursor.get("default") is None
    assert {(option["type"], option.get("const")) for option in mode["anyOf"]} == {
        ("string", "cursor"), ("null", None),
    }
    assert {option["type"] for option in cursor["anyOf"]} == {"string", "null"}

    meta = _json_schema(spec, operation)["properties"]["meta"]
    variants = [_resolved(spec, alternative) for alternative in meta["anyOf"]]
    assert {frozenset(variant["required"]) for variant in variants} == {
        frozenset({"page", "per_page", "total", "total_pages"}),
        frozenset({"per_page", "next_cursor"}),
    }
    for variant in variants:
        properties = variant["properties"]
        assert properties.keys() == set(variant["required"])
        for field in properties.keys() - {"next_cursor"}:
            assert properties[field]["type"] == "integer"
        if "next_cursor" in properties:
            assert {option["type"] for option in properties["next_cursor"]["anyOf"]} == {"string", "null"}


def test_openapi_d1_and_v2_distinguish_nullable_fields_from_absence():
    spec = TestClient(app).get("/openapi.json").json()
    detections = spec["paths"][_DETECTIONS]["get"]
    body = _json_schema(spec, detections)
    assert {"data", "meta"} <= set(body["required"])
    row = _resolved(spec, body["properties"]["data"]["items"])
    for field in ("snapshot_url", "thumbnail_url"):
        assert field in row["required"]
        assert {"string", "null"} == {item["type"] for item in row["properties"][field]["anyOf"]}
    assert "404" in detections["responses"]

    timeseries = spec["paths"][_V2]["get"]
    data = _resolved(spec, _json_schema(spec, timeseries)["properties"]["data"])
    bucket = _resolved(spec, data["properties"]["series"]["items"])
    assert "entries" in bucket["properties"] and "entries" not in bucket["required"]
    assert "shift" in bucket["required"]
    assert {"type": "null"} in bucket["properties"]["shift"]["anyOf"]
    summary = _resolved(spec, data["properties"]["summary"])
    assert "peak" in summary["required"]
    assert {"type": "null"} in summary["properties"]["peak"]["anyOf"]
    assert "404" in timeseries["responses"]


@pytest.mark.parametrize(
    ("path", "method", "status", "required_field", "errors"),
    [
        ("/auth/me", "get", "200", "last_login_at", ("401",)),
        ("/zones", "get", "200", "capacity", ("400", "401")),
        ("/zones", "post", "201", "capacity", ("400", "401", "403", "409", "500")),
        ("/zones/{zone_id}", "put", "200", "capacity", ("400", "401", "403", "404", "409")),
        ("/zones/{zone_id}", "delete", "204", None, ("400", "401", "403", "404", "409")),
        ("/cameras", "post", "201", "code", ("400", "401", "403", "409")),
        ("/cameras/{camera_id}", "delete", "204", None, ("400", "401", "403", "404", "409")),
        ("/occupancy/summary", "get", "200", "highest_zone", ("400", "401", "404")),
        ("/occupancy/zones", "get", "200", "share_of_total_pct", ("400", "401", "404")),
        ("/occupancy/timeseries", "get", "200", "series", ("400", "401", "404")),
        ("/predictions/summary", "get", "200", "predicted_peak", ("400", "401", "404")),
        ("/predictions/timeseries", "get", "200", "now", ("400", "401", "404")),
        ("/predictions/zones", "get", "200", "predicted_peak", ("400", "401")),
        ("/violations/summary", "get", "200", "rate_per_1000_entries", ("400", "401", "404")),
        ("/violations/breakdown", "get", "200", "items", ("400", "401", "404")),
    ],
)
def test_openapi_followup_operations_describe_wire_contract(path, method, status, required_field, errors):
    spec = TestClient(app).get("/openapi.json").json()
    operation = spec["paths"][f"/api/v1{path}"][method]
    responses = operation["responses"]
    assert operation["security"] == [{"HTTPBearer": []}]
    assert "422" not in responses
    if required_field is None:
        assert "content" not in responses[status]
    else:
        envelope = _json_schema(spec, operation, status)
        assert {"success", "data"} <= set(envelope["required"])
        data = _resolved(spec, envelope["properties"]["data"])
        item = _resolved(spec, data["items"]) if data.get("type") == "array" else data
        assert required_field in item["required"]
    for error in errors:
        assert {"success", "error"} <= set(_json_schema(spec, operation, error)["required"])


def test_openapi_followup_distinguishes_unavailable_data_from_missing_fields():
    spec = TestClient(app).get("/openapi.json").json()
    p2 = _get_data_schema(spec, "/predictions/timeseries")
    p2_bucket = _resolved(spec, p2["properties"]["series"]["items"])
    p3 = _resolved(spec, _get_data_schema(spec, "/predictions/zones")["items"])
    v1 = _get_data_schema(spec, "/violations/summary")
    rate = _resolved(spec, v1["properties"]["rate_per_1000_entries"])
    for schema, fields in (
        (_get_data_schema(spec, "/auth/me"), ("last_login_at",)),
        (_get_data_schema(spec, "/occupancy/summary"), ("peak",)),
        (_get_data_schema(spec, "/predictions/summary"), ("predicted_peak",)),
        (p2, ("now",)),
        (p2_bucket, ("actual", "predicted", "lower", "upper")),
        (p3, ("predicted_peak", "predicted_utilization_pct", "status", "status_label")),
        (rate, ("value",)),
    ):
        assert set(fields) <= set(schema["required"])
        for field in fields:
            assert {"type": "null"} in schema["properties"][field]["anyOf"]


def test_openapi_followup_describes_occupancy_totals_and_bucket_keys():
    spec = TestClient(app).get("/openapi.json").json()
    o2 = _json_schema(spec, spec["paths"]["/api/v1/occupancy/zones"]["get"])
    assert "meta" in o2["required"]
    meta = _resolved(spec, o2["properties"]["meta"])
    assert {"as_of", "total_current", "total_capacity"} <= set(meta["required"])
    assert meta["properties"]["total_current"]["type"] == "integer"
    zone = _resolved(spec, o2["properties"]["data"]["items"])
    peak_ref = next(part for part in zone["properties"]["peak"]["anyOf"] if "$ref" in part)
    peak_at = _resolved(spec, peak_ref)["properties"]["at"]
    assert peak_at["type"] == "string" and peak_at.get("format") != "date-time"

    o3 = _get_data_schema(spec, "/occupancy/timeseries")
    bucket = _resolved(spec, o3["properties"]["series"]["items"])
    assert {"bucket_start", "in", "out", "occupancy"} <= set(bucket["required"])
    assert bucket["properties"]["in"]["type"] == "integer"
    assert bucket["properties"]["bucket_start"]["format"] == "date-time"


def test_openapi_followup_describes_violation_denominator_and_group_keys():
    spec = TestClient(app).get("/openapi.json").json()
    v1 = _get_data_schema(spec, "/violations/summary")
    rate = _resolved(spec, v1["properties"]["rate_per_1000_entries"])
    assert "entries" in rate["required"]
    assert rate["properties"]["entries"]["type"] == "integer"

    v3 = _get_data_schema(spec, "/violations/breakdown")
    item = _resolved(spec, v3["properties"]["items"]["items"])
    assert "key" in item["required"]
    key = {variant["type"]: variant for variant in item["properties"]["key"]["anyOf"]}
    assert set(key) == {"integer", "string"}
    assert set(key["string"]["enum"]) == {"restricted_zone", "safety_line"}


def test_openapi_keeps_authored_responses_on_each_cache_generation():
    subject = _App()

    def read_value(value: int) -> int:
        return value

    explicit_400 = {
        "description": "Invalid filter",
        "content": {
            "application/json": {"schema": _VALIDATION_SCHEMA},
            "application/vnd.validation+json": {"schema": _VALIDATION_SCHEMA},
        },
        "headers": {"X-Validation": {"schema": {"type": "string"}}},
    }
    authored_headers = {"X-Reason": {"schema": {"type": "string"}}}
    subject.get("/compatible", responses={400: explicit_400})(read_value)
    subject.get("/authored", openapi_extra={"responses": {"422": {"headers": authored_headers}}})(
        read_value
    )
    first = subject.openapi()
    compatible = first["paths"]["/compatible"]["get"]["responses"]
    assert "422" not in compatible
    assert compatible["400"] == explicit_400
    authored = first["paths"]["/authored"]["get"]["responses"]
    assert "400" not in authored
    assert authored["422"] == {
        "description": "Validation Error",
        "content": {
            "application/json": {"schema": {"$ref": "#/components/schemas/HTTPValidationError"}}
        },
        "headers": authored_headers,
    }
    assert "HTTPValidationError" in first["components"]["schemas"]
    assert _VALIDATION_SCHEMA not in first["components"]["schemas"].values()

    subject.get("/generated")(read_value)
    second = subject.openapi()
    generated = second["paths"]["/generated"]["get"]["responses"]
    assert "422" not in generated
    ref = generated["400"]["content"]["application/json"]["schema"]["$ref"]
    assert second["components"]["schemas"][ref.removeprefix("#/components/schemas/")] == (
        _VALIDATION_SCHEMA
    )
    assert second["paths"]["/compatible"] == first["paths"]["/compatible"]
    assert second["paths"]["/authored"] == first["paths"]["/authored"]
    assert subject.openapi() is second


def test_detection_export_openapi_describes_csv_and_unpaged_filters():
    operation = TestClient(app).get("/openapi.json").json()["paths"][_DETECTION_EXPORT]["get"]
    assert set(operation["responses"]["200"]["content"]) == {"text/csv"}
    assert "Content-Disposition" in operation["responses"]["200"]["headers"]
    assert "400" in operation["responses"] and "422" not in operation["responses"]
    for status in ("401", "404", "503"):
        assert set(operation["responses"][status]["content"]) == {"application/json"}
    assert operation["security"] == [{"HTTPBearer": []}]
    assert {param["name"] for param in operation["parameters"]} == {
        "q", "start_date", "end_date", "type", "zone_id", "camera_id",
        "direction", "has_snapshot", "sort",
    }


def test_map_openapi_describes_one_floor_and_drawable_objects():
    spec = TestClient(app).get("/openapi.json").json()
    operation = spec["paths"][_MAP]["get"]
    assert [p["name"] for p in operation["parameters"]] == ["floor"]
    assert operation["security"] and {"200", "400", "401", "404"} <= operation["responses"].keys()
    response = operation["responses"]["200"]["content"]["application/json"]["schema"]
    schemas = spec["components"]["schemas"]
    body = schemas[response["$ref"].split("/")[-1]]
    data = schemas[body["properties"]["data"]["$ref"].split("/")[-1]]
    assert set(data["required"]) == {"floor", "floor_plan", "updated_at", "thresholds", "zones", "cameras"}


def test_openapi_documents_full_hours_only_for_violation_timeseries():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    periods = {"today", "yesterday", "last_7_days", "last_30_days", "this_month", "last_month", "custom"}
    for route in ("summary", "timeseries", "breakdown"):
        operation = paths[f"/api/v1/violations/{route}"]["get"]
        schema = next(p["schema"] for p in operation["parameters"] if p["name"] == "period")
        expected = periods | {"last_24_full_hours"} if route == "timeseries" else periods
        assert set(schema["enum"]) == expected
        assert schema["default"] == "today"


def test_openapi_documents_events_stream():
    spec = TestClient(app).get("/openapi.json").json()
    live = spec["paths"]["/api/v1/stream/events"]["get"]
    assert set(live["responses"]["200"]["content"]) == {"text/event-stream"}
    assert {"401", "429", "503"} <= set(live["responses"])
    assert live["security"] == [{"HTTPBearer": []}]

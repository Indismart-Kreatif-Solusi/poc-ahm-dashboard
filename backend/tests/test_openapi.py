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
_STREAM = "/api/v1/cameras/event-counts/stream"
_CAMERA = "/api/v1/cameras/{camera_id}"
_ME = "/api/v1/auth/me"
_LOGOUT = "/api/v1/auth/logout"
_MAP = "/api/v1/map"


def test_public_openapi_documents_request_validation():
    client = TestClient(app)
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    refs = set()
    for path, method in ((_LOGIN, "post"), (_STREAM, "get"), (_CAMERA, "put"), (_MAP, "get")):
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
    for path, method in ((_CAMERA, "put"), (_STREAM, "get"), (_ME, "get")):
        assert spec["paths"][path][method]["security"] == [{"HTTPBearer": []}]

    for path in (_ME, "/health"):
        assert spec["paths"][path]["get"] == stock["paths"][path]["get"]
        assert "400" not in spec["paths"][path]["get"]["responses"]

    for path, method, status in (
        (_LOGIN, "post", "200"), (_STREAM, "get", "200"), (_LOGOUT, "post", "204")
    ):
        response = spec["paths"][path][method]["responses"][status]
        assert response == stock["paths"][path][method]["responses"][status]
    assert "content" not in spec["paths"][_LOGOUT]["post"]["responses"]["204"]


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

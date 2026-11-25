import asyncio
import json

import pytest
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.core.errors import http_exception_handler
from app.services import master


def test_unknown_path_returns_error_envelope(client):
    response = client.get("/api/v1/nope")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "NOT_FOUND", "message": "Not Found"},
    }


def test_method_not_allowed_returns_error_envelope(client):
    response = client.delete("/api/v1/zones")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_unhandled_error_returns_500_envelope(client_factory, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(master, "list_zones", boom)
    client = client_factory(raise_server_exceptions=False)

    response = client.get("/api/v1/zones")

    assert response.status_code == 500
    assert response.json() == {
        "success": False,
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "Terjadi kesalahan server",
        },
    }


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "VALIDATION_ERROR"),
        (401, "UNAUTHORIZED"),
        (403, "FORBIDDEN"),
        (404, "NOT_FOUND"),
        (405, "METHOD_NOT_ALLOWED"),
        (409, "CONFLICT"),
        (500, "INTERNAL_ERROR"),
        (418, "HTTP_ERROR"),
    ],
)
def test_http_exception_handler_maps_contract_codes(status, code):
    response = asyncio.run(
        http_exception_handler(None, StarletteHTTPException(status, "pesan"))  # type: ignore[arg-type]
    )
    body = json.loads(bytes(response.body))

    assert response.status_code == status
    assert body["error"]["code"] == code
    assert body["error"]["message"] == "pesan"


def test_malformed_json_reports_request_field(client):
    response = client.post(
        "/api/v1/zones",
        content=b"{",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"][0]["field"] == "request"


def test_cors_preflight_allows_frontend_host(client):
    response = client.options(
        "/api/v1/zones",
        headers={
            "Origin": settings.FRONTEND_HOST,
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST


def test_cors_preflight_rejects_unknown_origin(client):
    response = client.options(
        "/api/v1/zones",
        headers={
            "Origin": "http://evil.test",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers

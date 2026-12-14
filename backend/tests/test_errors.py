import asyncio
import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlmodel import col
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.core import middleware
from app.core.errors import AppError, http_exception_handler
from app.core.middleware import (
    AuthMiddleware,
    BodyLimitMiddleware,
    BufferedBodyLimitMiddleware,
)
from app.core.security import decode_token
from app.database import get_session
from app.main import app
from app.models import AuthSession, Floor
from app.services import master


def test_unknown_path_returns_error_envelope(client):
    response = client.get("/nope")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "NOT_FOUND", "message": "Not Found"},
    }


def test_method_not_allowed_returns_error_envelope(admin_client):
    response = admin_client.delete("/api/v1/auth/me")

    assert response.status_code == 405
    assert response.json() == {
        "success": False,
        "error": {"code": "METHOD_NOT_ALLOWED", "message": "Method Not Allowed"},
    }
    assert "GET" in response.headers["Allow"].split(", ")


def test_unhandled_error_returns_500_envelope(authed_client_factory, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(master, "list_zones", boom)
    client = authed_client_factory("admin", raise_server_exceptions=False)

    response = client.get("/api/v1/zones", headers={"Origin": settings.FRONTEND_HOST})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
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


def test_malformed_json_reports_request_field(admin_client):
    response = admin_client.post(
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


def test_body_too_large_uses_error_envelope(admin_client):
    body = b'{"name": "' + b"x" * (70 * 1024) + b'", "type": "parking", "capacity": 1}'

    response = admin_client.post(
        "/api/v1/zones",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_logout_requires_bearer_before_body_validation(client):
    response = client.post("/api/v1/auth/logout", content=b"{")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    ("chunks", "length", "status"),
    [
        ([b" " * 32768, b" " * 32768], None, 400),
        ([b" " * 32768, b" " * 32769], None, 413),
        ([b" " * 32768, b" " * 32769], "1", 413),
    ],
)
def test_streamed_body_limit_and_cors(chunks, length, status):
    async def request():
        async def body():
            for chunk in chunks:
                yield chunk

        headers = {"Origin": settings.FRONTEND_HOST, "Content-Type": "application/json"}
        if length is not None:
            headers["Content-Length"] = length
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post("/api/v1/auth/login", content=body(), headers=headers)

    response = asyncio.run(request())
    assert response.status_code == status
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
    if status == 413:
        assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


@pytest.mark.parametrize(
    ("chunks", "status", "read_count"),
    [
        ([b"x" * 32768, b"x" * 32768], 200, 2),
        ([b"x" * 65536, b"x", b"not consumed"], 413, 2),
    ],
)
def test_stream_limit_precedes_endpoint_side_effects(chunks, status, read_count):
    reached = []
    consumed = []
    test_app = FastAPI()

    @test_app.post("/api/v1/auth/login")
    async def endpoint(request: Request):
        reached.append(True)
        return {"size": len(await request.body())}

    test_app.add_middleware(BufferedBodyLimitMiddleware)
    test_app.add_middleware(AuthMiddleware)
    test_app.add_middleware(BodyLimitMiddleware)
    test_app.add_middleware(
        CORSMiddleware, allow_origins=[settings.FRONTEND_HOST], allow_methods=["*"]
    )

    async def request():
        async def body():
            for chunk in chunks:
                consumed.append(chunk)
                yield chunk

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=test_app), base_url="http://test"
        ) as client:
            return await client.post("/api/v1/auth/login", content=body())

    response = asyncio.run(request())
    assert response.status_code == status
    assert len(consumed) == read_count
    if status == 413:
        assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
        assert not reached
    else:
        assert reached
        assert response.json() == {"size": 65536}


@pytest.mark.parametrize(
    ("method", "path", "headers"),
    [
        ("POST", "/api/v1/auth/login", {"Content-Type": "application/json"}),
        ("OPTIONS", "/api/v1/zones", {"Access-Control-Request-Method": "POST"}),
    ],
    ids=["request", "preflight"],
)
def test_stalled_body_returns_408_with_cors(method, path, headers, monkeypatch):
    monkeypatch.setattr(middleware, "_BODY_TIMEOUT_SECONDS", 0.05)
    finished = False

    async def request():
        async def body():
            nonlocal finished
            yield b" "
            await asyncio.sleep(0.15)
            finished = True
            yield b" "

        async with (
            asyncio.timeout(1),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            return await client.request(
                method,
                path,
                content=body(),
                headers={**headers, "Origin": settings.FRONTEND_HOST},
            )

    response = asyncio.run(request())
    assert response.status_code == 408
    assert response.headers.get("connection") == "close"
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "REQUEST_TIMEOUT"
    assert not finished


@pytest.mark.parametrize(
    ("frames", "expected_reads"),
    [
        ([(2, True), (4, True), (6, True), (8, False)], 3),
        ([(5.25, False)], 1),
    ],
    ids=["regular-chunks", "immediately-ready-late-final-frame"],
)
def test_body_deadline_uses_total_elapsed_time(frames, expected_reads, monkeypatch):
    async def request():
        loop = asyncio.get_running_loop()
        started = loop.time()
        elapsed = 0
        read_count = 0
        sent = []
        reached = False

        async def receive():
            nonlocal elapsed, read_count
            if len(frames) > 1:
                await asyncio.sleep(0)
            elapsed, more_body = frames[read_count]
            read_count += 1
            return {"type": "http.request", "body": b"x", "more_body": more_body}

        async def send(message):
            sent.append(message)

        async def endpoint(scope, receive, send):
            nonlocal reached
            reached = True
            await Response()(scope, receive, send)

        with monkeypatch.context() as patch:
            patch.setattr(loop, "time", lambda: started + elapsed)
            scope = {"type": "http", "http_version": "2"}
            await BufferedBodyLimitMiddleware(endpoint)(scope, receive, send)

        assert [message["type"] for message in sent] == [
            "http.response.start",
            "http.response.body",
        ]
        assert sent[0]["status"] == 408
        assert b"connection" not in dict(sent[0]["headers"])
        assert read_count == expected_reads
        assert not reached

    asyncio.run(request())


def test_body_deadline_does_not_limit_streaming_response(monkeypatch):
    monkeypatch.setattr(middleware, "_BODY_TIMEOUT_SECONDS", 0.05)
    test_app = FastAPI()
    test_app.add_middleware(BufferedBodyLimitMiddleware)

    @test_app.post("/")
    async def endpoint(request: Request):
        body = await request.body()

        async def events():
            yield body
            await asyncio.sleep(0.1)
            yield b"data: second\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    async def request():
        async with (
            asyncio.timeout(1),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=test_app), base_url="http://test"
            ) as client,
        ):
            return await client.post("/", content=b"data: first\n\n")

    response = asyncio.run(request())
    assert response.status_code == 200
    assert response.content == b"data: first\n\ndata: second\n\n"


@pytest.mark.parametrize(
    ("error_type", "on_cancellation"),
    [(TimeoutError, False), (asyncio.CancelledError, False), (TimeoutError, True)],
    ids=["transport-timeout", "independent-cancellation", "transport-timeout-on-cancellation"],
)
def test_body_deadline_preserves_receive_exception(error_type, on_cancellation, monkeypatch):
    monkeypatch.setattr(middleware, "_BODY_TIMEOUT_SECONDS", 0.05)
    error = error_type("transport stopped")

    async def request():
        async def receive():
            if on_cancellation:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    raise error
            raise error

        async def unexpected(*_args):
            pytest.fail("transport exception reached the endpoint or sent a response")

        async with asyncio.timeout(1):
            await BufferedBodyLimitMiddleware(unexpected)({"type": "http"}, receive, unexpected)

    with pytest.raises(error_type) as raised:
        asyncio.run(request())
    assert raised.value is error


@pytest.mark.parametrize("path", ["/api/v1/zones", "/api/v1/unknown"])
def test_auth_rejects_stream_before_reading_body(path):
    consumed = []

    async def request():
        async def body():
            consumed.append(True)
            yield b"x" * 65537

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post(path, content=body())

    response = asyncio.run(request())
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert not consumed


def test_declared_oversize_precedes_auth_and_preserves_cors(client):
    response = client.post(
        "/api/v1/unknown",
        content=b"x",
        headers={
            "Content-Length": "65537",
            "Origin": settings.FRONTEND_HOST,
        },
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST


@pytest.mark.parametrize(("length", "status"), [(None, 413), ("65537", 413), (None, 200)])
def test_cors_preflight_enforces_body_limit(length, status):
    async def request():
        async def body():
            yield b"x" * (65537 if status == 413 else 65536)

        headers = {
            "Origin": settings.FRONTEND_HOST,
            "Access-Control-Request-Method": "POST",
        }
        if length is not None:
            headers["Content-Length"] = length
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(
                "OPTIONS", "/api/v1/zones", content=body(), headers=headers
            )

    response = asyncio.run(request())
    assert response.status_code == status
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST
    if status == 413:
        assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_disconnect_during_body_does_not_raise_or_start_response():
    async def request():
        messages = iter([
            {"type": "http.request", "body": b"partial", "more_body": True},
            {"type": "http.disconnect"},
        ])
        sent = []

        async def receive():
            return next(messages)

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": "POST", "scheme": "http", "path": "/api/v1/auth/login",
            "raw_path": b"/api/v1/auth/login", "query_string": b"", "headers": [],
            "server": ("test", 80), "client": ("test", 1234),
        }
        await app(scope, receive, send)
        return sent

    assert asyncio.run(request()) == []


def test_unsupported_session_override_fails_closed(admin_client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: None)

    with pytest.raises(RuntimeError, match="get_session override must be a sync generator"):
        admin_client.get("/api/v1/zones")


def test_auth_closes_session_provider_before_routing(admin_client, session, monkeypatch):
    closed = []

    def override():
        try:
            yield session
        finally:
            closed.append(True)

    monkeypatch.setitem(app.dependency_overrides, get_session, override)
    response = admin_client.get("/api/v1/unknown")
    assert response.status_code == 404
    assert closed == [True]


def test_auth_failure_rolls_back_provider_and_cannot_be_suppressed(
    admin_client, session, monkeypatch
):
    token = admin_client.headers["Authorization"].split(" ", 1)[1]
    payload = decode_token(token, "access")
    auth_session = session.get(AuthSession, uuid.UUID(payload["sid"]))
    auth_session.revoked_at = datetime.now(UTC)
    session.commit()

    def override():
        session.add(Floor(name="Provider transaction marker"))
        session.flush()
        try:
            yield session
        except AppError:
            session.rollback()
        else:
            session.commit()

    monkeypatch.setitem(app.dependency_overrides, get_session, override)
    response = admin_client.get("/api/v1/unknown")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    marker = session.execute(
        select(Floor).where(col(Floor.name) == "Provider transaction marker")
    ).scalar_one_or_none()
    assert marker is None


def test_unexpected_auth_provider_error_keeps_cors(authed_client_factory, monkeypatch):
    client = authed_client_factory("admin", raise_server_exceptions=False)

    def failing_provider():
        raise RuntimeError("session provider failed")
        yield

    monkeypatch.setitem(app.dependency_overrides, get_session, failing_provider)
    response = client.get("/api/v1/zones", headers={"Origin": settings.FRONTEND_HOST})

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.headers["access-control-allow-origin"] == settings.FRONTEND_HOST

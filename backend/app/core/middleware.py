"""Middleware auth: default-deny seluruh /api/v1."""

import asyncio
from contextlib import contextmanager
from functools import partial
from inspect import isgeneratorfunction, signature

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request

from app.core.errors import BEARER_CHALLENGE, AppError, error_json
from app.core.security import decode_token
from app.database import get_session
from app.deps import validate_access_payload

API_PREFIX = "/api/v1"
MAX_BODY_BYTES = 64 * 1024
_BODY_TIMEOUT_SECONDS = 5.0


class BodyLimitMiddleware:
    """Tolak Content-Length berlebih dengan envelope sebelum body dibaca."""

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            content_length = dict(scope["headers"]).get(b"content-length")
            if content_length is not None:
                try:
                    too_large = int(content_length) > self.max_bytes
                except ValueError:
                    too_large = False
                if too_large:
                    response = error_json(
                        413,
                        "PAYLOAD_TOO_LARGE",
                        "Ukuran request melebihi batas",
                    )
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)


class BufferedBodyLimitMiddleware:
    """Bound body size and receive time before a handler can perform side effects."""

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        body = bytearray()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _BODY_TIMEOUT_SECONDS
        rejection = None
        receive_raised_timeout = False
        try:
            async with asyncio.timeout_at(deadline):
                while True:
                    try:
                        message = await receive()
                    except TimeoutError:
                        receive_raised_timeout = True
                        raise
                    if message["type"] == "http.disconnect":
                        return
                    # An immediately ready receive can return before the timer callback runs.
                    if loop.time() >= deadline:
                        rejection = 408
                        break
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > self.max_bytes:
                        rejection = 413
                        break
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            if receive_raised_timeout:
                raise
            rejection = 408

        if rejection is not None:
            if rejection == 408:
                # The unread body prevents reuse of this HTTP/1.x connection.
                headers = (
                    {"Connection": "close"} if scope["http_version"] in ("1.0", "1.1") else None
                )
                response = error_json(
                    408, "REQUEST_TIMEOUT", "Waktu menerima body habis", headers=headers
                )
            else:
                response = error_json(413, "PAYLOAD_TOO_LARGE", "Ukuran request melebihi batas")
            await response(scope, receive, send)
            return

        async def replay():
            nonlocal body
            if body is not None:
                buffered = bytes(body)
                body = None
                return {"type": "http.request", "body": buffered, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


class LimitedCORSMiddleware(CORSMiddleware):
    """Apply the same body limit before CORS short-circuits preflight requests."""

    def __init__(self, app, **kwargs) -> None:
        super().__init__(app, **kwargs)
        self.limited_preflight = BodyLimitMiddleware(
            BufferedBodyLimitMiddleware(super().__call__)
        )

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["method"] == "OPTIONS":
            headers = Headers(scope=scope)
            if "origin" in headers and "access-control-request-method" in headers:
                cors_send = partial(self.send, send=send, request_headers=headers)
                await self.limited_preflight(scope, receive, cors_send)
                return
        await super().__call__(scope, receive, send)


PUBLIC_PATHS = frozenset(
    {
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
    }
)


def _is_protected(path: str) -> bool:
    if path in PUBLIC_PATHS:
        return False
    return path == API_PREFIX or path.startswith(f"{API_PREFIX}/")


class AuthMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not _is_protected(scope["path"]):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise AppError(401, "UNAUTHORIZED", "Bearer token wajib dikirim")
            payload = decode_token(token, "access")

            def validate_session():
                provider = request.app.dependency_overrides.get(
                    get_session, get_session
                )
                if not isgeneratorfunction(provider):
                    raise RuntimeError("get_session override must be a sync generator")
                try:
                    signature(provider).bind()
                except TypeError as exc:
                    raise RuntimeError(
                        "get_session override must take no arguments"
                    ) from exc
                validation_error = None
                with contextmanager(provider)() as session:
                    try:
                        validate_access_payload(session, payload)
                    except Exception as exc:
                        validation_error = exc
                        raise
                if validation_error is not None:
                    raise validation_error

            await run_in_threadpool(validate_session)
            request.state.access_payload = payload
        except AppError as exc:
            response = error_json(
                exc.status_code,
                exc.code,
                exc.message,
                headers=BEARER_CHALLENGE if exc.status_code == 401 else None,
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

import json
import logging
from collections.abc import Iterable
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.routing import BaseRoute, Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

_METHODS = frozenset(
    ("CONNECT", "DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "TRACE")
)


class RedactExceptionDetails(logging.Filter):
    """Keep error severity and type, not diagnostic strings or traceback chains."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        if error is None and isinstance(record.args, tuple):
            error = next(
                (arg for arg in record.args if isinstance(arg, BaseException)), None
            )
        if error is not None:
            record.msg = "Exception in %s (%s)"
            record.args = (record.name, type(error).__name__)
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return True


redact_exception_details = RedactExceptionDetails()


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp, initial_routes: Iterable[BaseRoute]) -> None:
        self.app = app
        self._route_templates = {
            route.endpoint: route.path_format
            for route in initial_routes
            if isinstance(route, Route)
        }

    def _route_template(self, scope: Scope) -> str:
        route = scope.get("fastapi", {}).get("effective_route_context") or scope.get(
            "route"
        )
        template = getattr(route, "path_format", None)
        if template:
            return template
        endpoint = scope.get("endpoint")
        if endpoint is None:
            return "<unrouted>"
        return self._route_templates.get(endpoint, "<unrouted>")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        start = perf_counter()
        status = None
        error_type = None

        async def logged_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", [])
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, logged_send)
        except Exception as exc:
            error_type = type(exc).__name__
            raise
        finally:
            method = scope["method"]
            event = {
                "request_id": request_id,
                "method": method if method in _METHODS else "<other>",
                "route": self._route_template(scope),
                "status": status,
                "duration_ms": round((perf_counter() - start) * 1000, 3),
            }
            error_type = error_type or scope.get("state", {}).get("request_error_type")
            if error_type is not None:
                event["error_type"] = error_type
            level = (
                logging.ERROR
                if error_type or (status is not None and status >= 500)
                else logging.INFO
            )
            logger.log(level, "%s", json.dumps(event))

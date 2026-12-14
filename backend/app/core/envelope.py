from typing import Any


def ok(data: Any, meta: dict | None = None) -> dict:
    body: dict = {"success": True, "data": data}
    if meta is not None:
        body["meta"] = meta
    return body

"""Run against a playground wired to an isolated, seeded local dev database."""

import json
import os
from contextlib import closing
from http.client import HTTPConnection
from urllib.parse import urlsplit

base = urlsplit(os.environ.get("PLAYGROUND_TEST_URL", "http://127.0.0.1:8088"))
authorization = {}


def open_request(client, method, path, payload=None, **headers):
    body = json.dumps(payload) if payload is not None else None
    if body is not None:
        headers.setdefault("Content-Type", "application/json")
    client.request(method, path, body, {**authorization, **headers})
    return client.getresponse()


def request(method, path, payload=None, status=200, **headers):
    with closing(HTTPConnection(base.hostname, base.port, timeout=5)) as client:
        response = open_request(client, method, path, payload, **headers)
        raw = response.read()
        assert response.status == status, (path, response.status)
        return json.loads(raw) if raw else None


def snapshot(response):
    assert response.status == 200, response.status
    event = b""
    payload = b""
    while line := response.readline():
        if line.startswith(b"event: "):
            event = line.strip().removeprefix(b"event: ")
        elif line.startswith(b"data: "):
            payload = line.strip().removeprefix(b"data: ")
        elif not line.strip() and event == b"camera.event_counts.snapshot":
            return json.loads(payload)["data"]
    raise AssertionError("stream closed before the next snapshot")


def count(rows, camera_id):
    return next(row["event_count"] for row in rows if row["camera"]["id"] == camera_id)


def main():
    credentials = {
        "username": os.environ.get("PLAYGROUND_TEST_USER", "viewer"),
        "password": os.environ["PLAYGROUND_TEST_PASSWORD"],
    }
    token = request("POST", "/api/login", credentials)["access_token"]
    authorization["Authorization"] = f"Bearer {token}"
    catalog = request("GET", "/api/catalog")
    active_zones = {zone["id"] for zone in catalog["zones"]}
    camera_a, *others = [cam for cam in catalog["cameras"] if cam["zone"]["id"] in active_zones]
    zone_a = camera_a["zone"]["id"]
    camera_b = next(cam for cam in others if cam["zone"]["id"] != zone_a)
    scoped_path = f"/api/stream?zone_id={zone_a}"
    id_a, id_b = camera_a["id"], camera_b["id"]
    with (
        closing(HTTPConnection(base.hostname, base.port, timeout=5)) as client_a,
        closing(HTTPConnection(base.hostname, base.port, timeout=5)) as client_all,
    ):
        stream_a = open_request(client_a, "GET", scoped_path)
        stream_all = open_request(client_all, "GET", "/api/stream")
        before_a = snapshot(stream_a)
        before_all = snapshot(stream_all)
        request("POST", "/api/detections", {"camera_id": id_a}, status=403, Origin="https://other.invalid")
        request("POST", "/api/detections", {"camera_id": id_a}, status=201)
        after_a = snapshot(stream_a)
        after_all = snapshot(stream_all)
        assert count(after_a, id_a) == count(before_a, id_a) + 1
        assert count(after_all, id_a) == count(before_all, id_a) + 1
        print("PASS: initial snapshots, cross-origin rejection, committed detection increments counts")

        request("POST", "/api/detections", {"camera_id": id_b}, status=201)
        assert count(snapshot(stream_all), id_b) == count(after_all, id_b) + 1
        client_a.sock.settimeout(0.4)
        try:
            unexpected = snapshot(stream_a)
        except TimeoutError:
            pass
        else:
            raise AssertionError(f"zone A received a zone B update: {unexpected!r}")
        stream_a.close()
        print("PASS: zone B changes the unfiltered stream but not zone A")

    request("POST", "/api/detections", {"camera_id": id_a}, status=201)
    with closing(HTTPConnection(base.hostname, base.port, timeout=5)) as reconnected:
        rows = snapshot(open_request(reconnected, "GET", scoped_path))
        assert count(rows, id_a) == count(after_a, id_a) + 1
    print("PASS: reconnect snapshot includes a detection committed while disconnected")


if __name__ == "__main__":
    main()

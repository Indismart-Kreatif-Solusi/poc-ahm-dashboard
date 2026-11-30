"""Run pytest against a fresh, local Docker Compose PostgreSQL project."""

import os
import signal
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

_BACKEND = Path(__file__).resolve().parents[1]


def _docker_host() -> str:
    host = os.environ.get("DOCKER_HOST")
    if not host:
        context = os.environ.get("DOCKER_CONTEXT") or subprocess.check_output(
            ["docker", "context", "show"], text=True
        ).strip()
        host = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}", "--", context],
            text=True,
        ).strip()
    endpoint = urlsplit(host)
    if (
        endpoint.scheme != "unix"
        or not endpoint.path.startswith("/")
        or endpoint.netloc
        or endpoint.query
        or endpoint.fragment
    ):
        raise ValueError("Docker must use a trusted local Unix socket")
    return host


def _run() -> int:
    project = f"ahm-test-{uuid4().hex}"
    env = {
        **os.environ,
        "DOCKER_HOST": _docker_host(),
        "TEST_CONTAINER_TOKEN": project,
        "TEST_DATABASE_DISPOSABLE": "1",
        "TEST_POSTGRES_USER": "test_user",
        "TEST_POSTGRES_PASSWORD": "test_only@%:password",
        "TEST_POSTGRES_DB": "ahm_disposable_test",
        "TEST_POSTGRES_HOST": "127.0.0.1",
    }
    env.pop("DOCKER_CONTEXT", None)
    compose = [
        "docker", "compose", "--env-file", os.devnull,
        "-p", project, "-f", "docker-compose.test.yml",
    ]

    status = 1
    try:
        subprocess.run([*compose, "up", "-d", "--wait"], cwd=_BACKEND, env=env, check=True)
        container_id = subprocess.check_output(
            [*compose, "ps", "-q", "db"], cwd=_BACKEND, env=env, text=True
        ).strip()
        address = subprocess.check_output(
            [*compose, "port", "db", "5432"], cwd=_BACKEND, env=env, text=True
        ).strip()
        host, _, port = address.rpartition(":")
        if not container_id or host != env["TEST_POSTGRES_HOST"] or not port.isdecimal():
            raise ValueError("Compose did not report a test container with a loopback port")
        env.update(TEST_CONTAINER_ID=container_id, TEST_POSTGRES_PORT=port)
        status = subprocess.run(
            [sys.executable, "-m", "pytest", *sys.argv[1:]], cwd=_BACKEND, env=env, check=False
        ).returncode
    finally:
        # A second Ctrl+C should not interrupt teardown.
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            subprocess.run([*compose, "down"], cwd=_BACKEND, env=env, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"Could not clean up Compose project {project}: {exc}", file=sys.stderr)
            status = status or 1
        finally:
            signal.signal(signal.SIGINT, previous)

    return status if status >= 0 else 128 - status


def _main() -> int:
    try:
        return _run()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Integration runner: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(_main())

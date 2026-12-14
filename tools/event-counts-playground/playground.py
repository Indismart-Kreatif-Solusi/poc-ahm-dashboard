# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "fastapi==0.165.0",
#   "httpx==0.28.1",
#   "psycopg[binary]==3.3.9",
#   "uvicorn==0.54.0",
# ]
# ///
import os
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated

import httpx
import psycopg
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

HERE = Path(__file__).resolve().parent
CAMERAS = "/api/v1/cameras"
MAX_ID = 2_147_483_647
DB_NAME = os.getenv("POSTGRES_DB", "ahm_dashboard")
DB_PORT = int(os.getenv("POSTGRES_PORT", "5432"))


def loopback(host: str) -> str:
    address = ip_address("127.0.0.1" if host == "localhost" else host)
    if not address.is_loopback:
        raise ValueError("Playground hanya boleh terhubung ke API dan PostgreSQL lokal.")
    return str(address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    target = httpx.URL(os.getenv("PLAYGROUND_API_URL", "http://127.0.0.1:8000"))
    if (
        target.scheme not in ("http", "https")
        or target.userinfo or target.path != "/" or target.query or target.fragment
    ):
        raise ValueError("PLAYGROUND_API_URL harus berupa origin HTTP(S) lokal tanpa path.")
    app.state.db_host = loopback(os.getenv("PLAYGROUND_DB_HOST", "127.0.0.1"))
    async with httpx.AsyncClient(
        base_url=target.copy_with(host=loopback(target.host)),
        trust_env=False,
        timeout=httpx.Timeout(25, connect=3),
    ) as client:
        app.state.api = client
        yield


async def same_origin(request: Request):
    origin = request.headers.get("origin")
    if origin is not None and origin != f"http://{request.url.netloc}":
        raise HTTPException(403, "Origin tidak diizinkan.")


app = FastAPI(
    lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
    dependencies=[Depends(same_origin)],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(httpx.HTTPError)
async def backend_error(_: Request, exc: httpx.HTTPError):
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.is_error:
        response = exc.response
        try:
            message = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = f"API mengembalikan HTTP {response.status_code}."
        return JSONResponse({"detail": message}, status_code=response.status_code)
    return JSONResponse({"detail": "Tidak bisa membaca respons API lokal."}, status_code=502)


Auth = Annotated[str, Header(alias="Authorization", pattern=r"^Bearer \S+$")]
ZoneId = Annotated[int | None, Query(ge=1, le=MAX_ID)]


async def api_data(request: Request, path: str, authorization: str):
    response = await request.app.state.api.get(path, headers={"Authorization": authorization})
    return response.raise_for_status().json()["data"]


@app.get("/")
async def index():
    return FileResponse(HERE / "index.html", headers={
        "Content-Security-Policy": (
            "default-src 'self'; img-src data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'none'"
        ),
    })


@app.get("/ui.js")
async def script():
    return FileResponse(HERE / "ui.js", media_type="text/javascript")


@app.get("/api/target")
async def target(request: Request):
    return {
        "api": str(request.app.state.api.base_url),
        "database": f"{request.app.state.db_host}:{DB_PORT}/{DB_NAME}",
    }


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


@app.post("/api/login")
async def login(request: Request, body: Credentials):
    response = await request.app.state.api.post("/api/v1/auth/login", json=body.model_dump())
    return JSONResponse(
        {"access_token": response.raise_for_status().json()["data"]["access_token"]},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/catalog")
async def catalog(request: Request, authorization: Auth):
    cameras = await api_data(request, CAMERAS, authorization)
    zones = await api_data(request, "/api/v1/zones", authorization)
    return {
        "cameras": [{key: camera[key] for key in ("id", "code", "name", "zone")} for camera in cameras],
        "zones": [{key: zone[key] for key in ("id", "name")} for zone in zones],
    }


class DetectionWrite(BaseModel):
    camera_id: int = Field(strict=True, ge=1, le=MAX_ID)


@app.post("/api/detections", status_code=201)
async def create_detection(request: Request, body: DetectionWrite, authorization: Auth):
    cameras = await api_data(request, CAMERAS, authorization)
    camera = next((entry for entry in cameras if entry["id"] == body.camera_id), None)
    if camera is None:
        raise HTTPException(404, "Kamera tidak ditemukan di API lokal.")
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise HTTPException(503, "Atur POSTGRES_PASSWORD untuk database dev.")
    try:
        async with await psycopg.AsyncConnection.connect(
            hostaddr=request.app.state.db_host, port=DB_PORT, dbname=DB_NAME,
            user=os.getenv("POSTGRES_USER", "postgres"), password=password,
            connect_timeout=3, options="-c statement_timeout=3000",
        ) as connection:
            await connection.execute(
                """INSERT INTO public.detections
                   (kind, detected_at, zone_id, camera_id, direction, description)
                   VALUES ('people_flow', clock_timestamp(), %s, %s, 'IN', 'Event Counts Playground')""",
                (camera["zone"]["id"], body.camera_id),
            )
    except psycopg.Error as exc:
        raise HTTPException(503, "Penyimpanan gagal. Cek koneksi, izin tulis, dan kecocokan DB dengan API.") from exc
    return {"camera_id": body.camera_id, "zone_id": camera["zone"]["id"]}


async def open_stream(request: Request, authorization: Auth, zone_id: ZoneId = None):
    params = {} if zone_id is None else {"zone_id": zone_id}
    async with request.app.state.api.stream(
        "GET", f"{CAMERAS}/event-counts/stream", params=params,
        headers={"Authorization": authorization, "Accept": "text/event-stream"},
    ) as upstream:
        if upstream.is_error:
            await upstream.aread()
        upstream.raise_for_status()
        if not upstream.headers.get("content-type", "").startswith("text/event-stream"):
            raise HTTPException(502, "API tidak mengembalikan stream SSE.")
        yield upstream


@app.get("/api/stream")
async def stream(upstream: Annotated[httpx.Response, Depends(open_stream)]):
    async def chunks():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        except httpx.HTTPError:
            # After HTTP 200, a lost upstream is an EOF, not an SSE data frame.
            return

    return StreamingResponse(
        chunks(), media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    import asyncio
    import sys

    # Windows: uvicorn.run() memakai ProactorEventLoop, sedangkan psycopg async
    # menolaknya, sehingga POST /api/detections selalu 503 "Penyimpanan gagal".
    # Server.run() hanya membungkus serve() dengan asyncio.run(loop_factory=...),
    # jadi di Windows kita panggil langsung dengan SelectorEventLoop.
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=int(os.getenv("PLAYGROUND_PORT", "8088")),
        proxy_headers=False, access_log=False, ws="none",
    ))
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        server.run()

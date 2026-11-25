from sqlite3 import OperationalError

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.config import settings
from app.database import engine
from app.routes import zones

app = FastAPI(title=settings.PROJECT_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (zones.router,):
    app.include_router(router, prefix="/api/v1")


def _db_ping() -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")


@app.get("/health")
def health():
    try:
        _db_ping()
    except OperationalError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Database tidak dapat dihubungi",
                },
            },
        )
    return {"status": "ok"}

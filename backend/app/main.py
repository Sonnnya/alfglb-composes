from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.files import router as files_router
from app.db import async_engine
from app.models.files import File as FileTable

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup. No Alembic yet — create_all is enough for the
    # single `file` table we have. (File subclasses DeclarativeBase directly,
    # so its own metadata carries the table.)
    async with async_engine.begin() as conn:
        await conn.run_sync(FileTable.metadata.create_all)
    yield


app = FastAPI(title="AI Сварка — база знаний", lifespan=lifespan)

app.include_router(files_router)

app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "app1.html")


@app.get("/health")
def health():
    return {"status": "healthy"}

from pathlib import Path

# from app.api import files_router
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="AI Сварка — база знаний")

# Future API routers (documents, auth, ...) get included here,
# before the asset mount below.

app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")

# app.include_router(files_router)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "app1.html")


@app.get("/health")
def health():
    return {"status": "healthy"}

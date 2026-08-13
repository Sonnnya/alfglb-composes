"""File routes: upload (+ index into Qdrant), list, get, search, delete.

Minimal on purpose — enough to exercise upload → vector-DB indexing plus the
file-table routes (list/search/get/delete) from Swagger. Search is open-webui's
filename-glob ORM search over the `file` table, not vector search. The richer
upstream behaviour (background processing, knowledge linking, audio/STT, access
control) is intentionally left out for now.
"""

import asyncio
import hashlib
import logging
import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_verified_user
from app.db import get_async_session
from app.models.files import FileForm, FileListResponse, FileModelResponse, Files
from app.retrieval.async_client import ASYNC_VECTOR_DB_CLIENT
from app.retrieval.processing import (
    collection_name_for_file,
    process_file_to_vector_db,
)
from app.storage import Storage

log = logging.getLogger(__name__)
router = APIRouter(prefix="/files", tags=["files"])

PAGE_SIZE = 50


############################
# Upload and index a file
############################


@router.post("/", response_model=FileModelResponse)
async def upload_file(
    file: UploadFile = File(...),
    user=Depends(get_verified_user),
    db: AsyncSession = Depends(get_async_session),
):
    """Store an uploaded file, then extract + embed its text into Qdrant."""
    filename = os.path.basename(file.filename or "upload")
    file_id = str(uuid.uuid4())
    stored_name = f"{file_id}_{filename}"

    contents, file_path = await asyncio.to_thread(
        Storage.upload_file, file.file, stored_name, {}
    )
    file_hash = hashlib.sha256(contents).hexdigest()

    file_item = await Files.insert_new_file(
        user.id,
        FileForm(
            id=file_id,
            hash=file_hash,
            filename=filename,
            path=file_path,
            data={"status": "pending"},
            meta={
                "name": filename,
                "content_type": file.content_type
                if isinstance(file.content_type, str)
                else None,
                "size": len(contents),
            },
        ),
        db=db,
    )
    if not file_item:
        raise HTTPException(status_code=400, detail="Failed to persist file record")

    try:
        result = await process_file_to_vector_db(file_item, file_path)
        await Files.update_file_data_by_id(
            file_item.id,
            {
                "status": "completed",
                "content": result["content"],
                "chunks": result["chunks"],
                "collection_name": result["collection_name"],
            },
            db=db,
        )
    except Exception as e:
        log.exception("Failed to index file %s", file_item.id)
        await Files.update_file_data_by_id(
            file_item.id, {"status": "failed", "error": str(e)}, db=db
        )
        raise HTTPException(
            status_code=400, detail=f"File stored but indexing failed: {e}"
        )

    return await Files.get_file_by_id(file_item.id, db=db) or file_item


############################
# List / get
############################


@router.get("/", response_model=FileListResponse)
async def list_files(
    user=Depends(get_verified_user),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    db: AsyncSession = Depends(get_async_session),
):
    skip = (page - 1) * PAGE_SIZE
    # List all files, not just the current user's. Auth is a stub returning a
    # fixed dev user, so scoping by user_id would hide every pre-existing row
    # (e.g. files created by the open-webui fork under real user UUIDs). Restore
    # per-user scoping once real auth lands.
    return await Files.get_file_list(
        user_id=None, skip=skip, limit=PAGE_SIZE, db=db
    )


@router.get("/search", response_model=list[FileModelResponse])
async def search_files(
    filename: str = Query(
        ..., description="Filename glob to match, e.g. '*.pdf' or 'welding*'"
    ),
    content: bool = Query(
        True, description="Include extracted text (data.content) in each result"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    user=Depends(get_verified_user),
    db: AsyncSession = Depends(get_async_session),
):
    """Search files by filename glob via the file-table ORM — open-webui's
    original ``/files/search``. Declared before ``/{file_id}`` so this literal
    path wins over the path parameter."""
    # Stub auth is an admin, so search across all users (cf. list_files).
    user_id = None if user.role == "admin" else user.id
    files = await Files.search_files(
        user_id=user_id, filename=filename, skip=skip, limit=limit, db=db
    )
    if not files:
        raise HTTPException(
            status_code=404, detail="No files found matching the pattern."
        )
    if not content:
        for f in files:
            if f.data and "content" in f.data:
                del f.data["content"]
    return files


@router.get("/{file_id}", response_model=FileModelResponse)
async def get_file(
    file_id: str,
    user=Depends(get_verified_user),
    db: AsyncSession = Depends(get_async_session),
):
    file = await Files.get_file_by_id(file_id, db=db)
    if not file:
        raise HTTPException(status_code=404, detail="File not found")
    return file


############################
# Delete
############################


@router.delete("/{file_id}")
async def delete_file(
    file_id: str,
    user=Depends(get_verified_user),
    db: AsyncSession = Depends(get_async_session),
):
    file = await Files.get_file_by_id(file_id, db=db)
    if not file:
        raise HTTPException(status_code=404, detail="File not found")

    try:
        await ASYNC_VECTOR_DB_CLIENT.delete_collection(
            collection_name=collection_name_for_file(file_id)
        )
    except Exception as e:
        log.warning("Failed to delete vectors for %s: %s", file_id, e)

    if file.path:
        try:
            await asyncio.to_thread(Storage.delete_file, file.path)
        except Exception as e:
            log.warning("Failed to delete stored file %s: %s", file.path, e)

    await Files.delete_file_by_id(file_id, db=db)
    return {"status": True, "id": file_id}

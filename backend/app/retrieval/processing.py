"""Minimal file → vector-DB indexing pipeline.

Deliberately a single linear path (load → split → embed → upsert), inlined for
clarity. The upstream ``process_file`` has many branches (audio/STT, knowledge
collections, re-index from stored content); those are intentionally omitted
here and can be layered back on later.

Each file is indexed into its own logical collection ``file-{id}``, which the
multi-tenant Qdrant client maps onto the shared files collection with the
collection name as the tenant id.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.retrieval.async_client import ASYNC_VECTOR_DB_CLIENT
from app.retrieval.embeddings import embed_texts
from app.retrieval.loaders import Loader
from app.retrieval.main import SearchResult

log = logging.getLogger(__name__)


def collection_name_for_file(file_id: str) -> str:
    return f"file-{file_id}"


async def process_file_to_vector_db(file, file_path: str) -> dict:
    """Extract text from *file_path*, chunk + embed it, and upsert to Qdrant.

    Returns a summary dict: extracted ``content``, ``collection_name`` and the
    number of ``chunks`` written.
    """
    collection_name = collection_name_for_file(file.id)
    content_type = (file.meta or {}).get("content_type")

    # Load (offloaded to a thread inside aload — parsing is sync/CPU-bound).
    loader = Loader()
    docs = await loader.aload(file.filename, content_type, file_path)
    full_text = "\n".join(doc.page_content for doc in docs)

    # Split into chunks for embedding.
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
    )
    # Filter once, then derive texts from the same list so chunk[i] and
    # vector[i] stay aligned when zipped below (dropping empty chunks from only
    # one of the two would misalign vectors and silently lose trailing chunks).
    chunks = [c for c in splitter.split_documents(docs) if c.page_content.strip()]

    if not chunks:
        log.info("File %s produced no text chunks; nothing to index", file.id)
        return {"collection_name": collection_name, "content": full_text, "chunks": 0}

    texts = [c.page_content for c in chunks]

    # Embed (sync backend → run in a worker thread).
    vectors = await asyncio.to_thread(embed_texts, texts)

    items = [
        {
            "id": str(uuid.uuid4()),
            "text": chunk.page_content,
            "vector": vector,
            "metadata": {
                **(chunk.metadata or {}),
                "file_id": file.id,
                "name": file.filename,
                "source": file.filename,
            },
        }
        for chunk, vector in zip(chunks, vectors)
    ]

    await ASYNC_VECTOR_DB_CLIENT.upsert(collection_name=collection_name, items=items)
    log.info("Indexed %d chunks for file %s into %s", len(items), file.id, collection_name)

    return {"collection_name": collection_name, "content": full_text, "chunks": len(items)}


async def search_file(file_id: str, query: str, limit: int = 5) -> Optional[SearchResult]:
    """Embed *query* and return the nearest chunks stored for *file_id*."""
    collection_name = collection_name_for_file(file_id)
    vectors = await asyncio.to_thread(embed_texts, [query])
    return await ASYNC_VECTOR_DB_CLIENT.search(
        collection_name=collection_name, vectors=vectors, limit=limit
    )

"""Application settings.

Single source of truth for configuration. Values come from the environment
(and the repo-root ``.env`` file). We expose both a ``settings`` instance and
module-level constants, because the ported retrieval modules import them in
both styles (``settings.QDRANT_URI`` and ``from app.config import QDRANT_URI``).
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ — used to anchor the default upload directory.
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ── Relational database ─────────────────────────────────────────────
    DATABASE_URL: str = "postgresql://alfglb:123@localhost:5432/alfglb"
    DATABASE_ECHO: bool = False

    # ── Vector database ─────────────────────────────────────────────────
    VECTOR_DB: str = "qdrant"
    ENABLE_QDRANT_MULTITENANCY_MODE: bool = True

    QDRANT_URI: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION_PREFIX: str = "alfglb"
    QDRANT_ON_DISK: bool = False
    QDRANT_PREFER_GRPC: bool = False
    QDRANT_GRPC_PORT: int = 6334
    QDRANT_TIMEOUT: int = 30
    QDRANT_HNSW_M: int = 16

    # ── File storage ────────────────────────────────────────────────────
    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")

    # ── Retrieval / embeddings ──────────────────────────────────────────
    # Chunking for splitting extracted document text before embedding.
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 100

    # Embedding backend. "local" is a dependency-free deterministic embedder
    # (good enough to prove the pipeline end-to-end); "openai" calls an
    # OpenAI-compatible /embeddings endpoint (e.g. the litellm proxy below).
    RAG_EMBEDDING_ENGINE: str = "local"
    RAG_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    RAG_EMBEDDING_DIMENSION: int = 384

    # OpenAI-compatible endpoint (only used when RAG_EMBEDDING_ENGINE="openai").
    OPENAI_API_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_API_KEY: str | None = None


settings = Settings()

# Ensure the upload directory exists so LocalStorageProvider can write to it.
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)


# ── Module-level aliases ────────────────────────────────────────────────
# The Qdrant clients import these names directly.
DATABASE_URL = settings.DATABASE_URL
VECTOR_DB = settings.VECTOR_DB
QDRANT_URI = settings.QDRANT_URI
QDRANT_API_KEY = settings.QDRANT_API_KEY
QDRANT_COLLECTION_PREFIX = settings.QDRANT_COLLECTION_PREFIX
QDRANT_ON_DISK = settings.QDRANT_ON_DISK
QDRANT_PREFER_GRPC = settings.QDRANT_PREFER_GRPC
QDRANT_GRPC_PORT = settings.QDRANT_GRPC_PORT
QDRANT_TIMEOUT = settings.QDRANT_TIMEOUT
QDRANT_HNSW_M = settings.QDRANT_HNSW_M
UPLOAD_DIR = settings.UPLOAD_DIR

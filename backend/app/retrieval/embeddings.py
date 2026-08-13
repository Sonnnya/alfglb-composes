"""Text embedding — pluggable behind a single ``embed_texts`` entry point.

Two backends, selected by ``settings.RAG_EMBEDDING_ENGINE``:

- ``"local"`` (default): a dependency-free, deterministic hashing embedder. It
  is NOT semantically strong, but it turns text into stable, cosine-comparable
  vectors so the upload → Qdrant → search pipeline works end-to-end offline
  with nothing but Postgres and Qdrant running. Swap it for a real model later.
- ``"openai"``: calls an OpenAI-compatible ``/embeddings`` endpoint (e.g. the
  litellm proxy in ``.env``). Set ``RAG_EMBEDDING_ENGINE=openai`` and
  ``RAG_EMBEDDING_MODEL`` to a model your endpoint serves.

The seam mirrors open-webui's embedding-engine switch, so "building on top"
later is a config change, not a rewrite.
"""

from __future__ import annotations

import hashlib
import math
import re

from app.config import settings

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def embedding_dimension() -> int:
    """Vector size the collection should be created with."""
    return settings.RAG_EMBEDDING_DIMENSION


def _local_embed_one(text: str, dim: int) -> list[float]:
    """Deterministic hashing embedding: bag-of-words → fixed-dim unit vector."""
    vec = [0.0] * dim
    for token in _TOKEN_RE.findall(text.lower()):
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h >> 8) & 1 == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        # Qdrant's cosine distance is undefined for the zero vector; emit a
        # stable non-zero unit vector for empty/tokenless chunks instead.
        vec[0] = 1.0
        return vec
    return [v / norm for v in vec]


def _local_embed(texts: list[str]) -> list[list[float]]:
    dim = embedding_dimension()
    return [_local_embed_one(t, dim) for t in texts]


def _openai_embed(texts: list[str]) -> list[list[float]]:
    import httpx

    base = settings.OPENAI_API_BASE_URL.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if settings.OPENAI_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OPENAI_API_KEY}"

    resp = httpx.post(
        f"{base}/embeddings",
        headers=headers,
        json={"model": settings.RAG_EMBEDDING_MODEL, "input": texts},
        timeout=60.0,
    )
    resp.raise_for_status()
    data = resp.json()["data"]
    # Preserve request order regardless of how the API returns the items.
    return [item["embedding"] for item in sorted(data, key=lambda d: d["index"])]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts into vectors. Synchronous (call in a thread)."""
    if not texts:
        return []
    if settings.RAG_EMBEDDING_ENGINE == "openai":
        return _openai_embed(texts)
    return _local_embed(texts)

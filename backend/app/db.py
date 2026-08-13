"""Database engines and session helpers.

Architecture (kept from the upstream open-webui design, trimmed to what we
use): a **sync** engine reserved for startup/schema work, and an **async**
engine used for all runtime request handling. Runtime code should only ever
touch the async helpers below.
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager, contextmanager

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import DATABASE_URL, settings

# When enabled, get_async_db_context() reuses a caller-supplied session instead
# of opening its own. Off by default — each repository call gets a fresh session.
DATABASE_ENABLE_SESSION_SHARING = False


def _to_psycopg(url: str) -> str:
    """Force the psycopg (v3) driver — it serves both sync and async, so we
    don't need psycopg2 installed for the sync engine."""
    if url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    return url


def _make_async_url(url: str) -> str:
    """Convert a sync database URL to its async-driver equivalent."""
    if url.startswith("sqlite:///") or url.startswith("sqlite://"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return _to_psycopg(url)


SYNC_DATABASE_URL = _to_psycopg(DATABASE_URL)
ASYNC_DATABASE_URL = _make_async_url(DATABASE_URL)

# psycopg v3 cannot run async under Windows' default ProactorEventLoop; switch
# to the selector policy before the engine is created. Import-time is early
# enough to cover every entry point (uvicorn workers, --reload, direct runs).
if sys.platform == "win32" and ASYNC_DATABASE_URL.startswith("postgresql+psycopg://"):
    import asyncio

    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


# ── Sync engine (startup / schema only) ─────────────────────────────────
_sync_connect_args = (
    {"check_same_thread": False} if SYNC_DATABASE_URL.startswith("sqlite") else {}
)
engine = create_engine(
    SYNC_DATABASE_URL, echo=settings.DATABASE_ECHO, connect_args=_sync_connect_args
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


get_db = contextmanager(get_session)


# ── Async engine (all runtime operations) ───────────────────────────────
_async_connect_args = (
    {"check_same_thread": False} if ASYNC_DATABASE_URL.startswith("sqlite") else {}
)
async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=settings.DATABASE_ECHO,
    pool_pre_ping=True,
    connect_args=_async_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def get_async_session():
    """Async session generator for FastAPI ``Depends()``."""
    async with AsyncSessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()


@asynccontextmanager
async def get_async_db():
    """Async context manager for use outside FastAPI dependency injection."""
    async with AsyncSessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()


@asynccontextmanager
async def get_async_db_context(db: AsyncSession | None = None):
    """Reuse an existing session when session-sharing is enabled, else open one.

    This lets repository methods accept an optional caller session and still
    work standalone. See models/files.py for the calling convention.
    """
    if isinstance(db, AsyncSession) and DATABASE_ENABLE_SESSION_SHARING:
        yield db
    else:
        async with get_async_db() as session:
            yield session

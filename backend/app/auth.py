"""Authentication — TEMPORARY STUB.

Real auth (JWT, sessions, trusted-header, OAuth cleanup) is deliberately
deferred. For now every request resolves to a single fixed development user so
the file/retrieval routes are usable without wiring up login. The dependency
names (`get_current_user`, `get_verified_user`) match the upstream contract, so
swapping in real auth later is a drop-in replacement.

The returned object exposes the attributes the routes read: id, email, name,
role.
"""

from __future__ import annotations

from pydantic import BaseModel


class StubUser(BaseModel):
    id: str = "dev-user"
    email: str = "dev@example.com"
    name: str = "Dev User"
    role: str = "admin"


_DEV_USER = StubUser()


async def get_current_user() -> StubUser:
    """Return the fixed development user. No token is checked (stub)."""
    return _DEV_USER


async def get_verified_user() -> StubUser:
    """Same as get_current_user for now; role gating comes with real auth."""
    return _DEV_USER

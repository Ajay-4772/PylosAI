"""Async SQLAlchemy engine, session factory, and PostgreSQL RLS tenant context."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an async SQLAlchemy engine and session factory."""
    engine = create_async_engine(database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_factory


async def set_tenant_context(session: AsyncSession, org_id: uuid.UUID) -> None:
    """Bind the current transaction to an organization ID for PostgreSQL RLS.

    Uses `set_config(..., is_local => true)` so the setting resets automatically
    at transaction end and is safe under connection pooling.
    """
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": str(org_id)},
    )

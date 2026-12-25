from collections.abc import AsyncIterator
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings


class Base(DeclarativeBase):
    """Declarative base for all TaleemOS SQLAlchemy 2.0 models."""


def create_db_engine(settings: Settings, *, use_runtime_url: bool = False) -> AsyncEngine:
    """Create an async SQLAlchemy 2.0 engine for PostgreSQL."""
    url = (
        settings.runtime_database_url
        if use_runtime_url and settings.runtime_database_url
        else settings.database_url
    )
    return create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


logger = logging.getLogger(__name__)


async def check_database_health(
    engine: AsyncEngine,
    *,
    include_error_type: bool = False,
) -> tuple[bool, str | None]:
    """Run a lightweight SELECT 1 probe against PostgreSQL.

    Returns (True, None) when reachable, or (False, safe_message) without exposing DSNs.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:
        logger.exception("Database health check failed (%s)", type(exc).__name__)
        if include_error_type:
            return False, f"Database connection unavailable ({type(exc).__name__})"
        return False, "Database connection unavailable"


async def get_unscoped_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield an unscoped AsyncSession for pre-auth or platform operations."""
    async with session_factory() as session:
        yield session

"""Database connection and session management."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.settings import get_settings
from backend.persistence.models import Base

logger = logging.getLogger(__name__)

# Global engine and session factory
_engine = None
_async_session_factory = None


def get_engine():
    """Get or create the database engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.environment == "development",
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        # Log database info without exposing credentials
        parsed = urlparse(settings.database_url)
        safe_info = f"{parsed.hostname}:{parsed.port or 'default'}{parsed.path}"
        logger.info("Database engine created: %s", safe_info)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get or create the async session factory."""
    global _async_session_factory
    if _async_session_factory is None:
        engine = get_engine()
        _async_session_factory = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
        logger.info("Database session factory created")
    return _async_session_factory


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional scope for database operations.

    Usage:
        async with get_session() as session:
            # Perform database operations
            await session.execute(...)
            await session.commit()
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db():
    """Initialize database tables.

    This function is idempotent and safe to call multiple times.
    It will only create tables that don't already exist.
    """
    try:
        engine = get_engine()
        async with engine.begin() as conn:
            # Create tables for memory models (sessions, messages)
            await conn.run_sync(Base.metadata.create_all)

            # Also create tables for app models (profiles, documents, generations, etc.)
            from backend.app.db.models import Base as AppBase

            await conn.run_sync(AppBase.metadata.create_all)
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error("Failed to initialize database: %s", e)
        raise


async def close_db():
    """Close database connections and cleanup resources."""
    global _engine, _async_session_factory
    if _engine:
        try:
            await _engine.dispose()
            logger.info("Database connections closed")
        except Exception as e:
            logger.error("Error closing database connections: %s", e)
        finally:
            # Always reset globals to prevent memory leaks
            _engine = None
            _async_session_factory = None

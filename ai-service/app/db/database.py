"""Async SQLAlchemy database layer.

The database schema is owned by the Spring Boot backend via Flyway
migrations. This module only builds connection infrastructure; it never
creates, alters, or drops database objects and never uses
``Base.metadata.create_all()``.
"""
from typing import Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import DatabaseConfigurationError, get_settings, parse_database_url

# Supabase (and most managed Postgres) requires SSL; asyncpg accepts the
# string "require" via its ``ssl`` connection argument.
_SSL_MODE = "require"

_engine: Optional[AsyncEngine] = None


def get_engine() -> AsyncEngine:
    """Return the lazily created async engine.

    The engine connects to the same Supabase PostgreSQL database used by
    the Spring Boot backend. Connections are opened lazily on first use,
    so importing this module never requires the database to be reachable.
    """
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise DatabaseConfigurationError(
                "DATABASE_URL is not configured. Copy ai-service/.env.example "
                "to ai-service/.env and set DATABASE_URL."
            )
        url = parse_database_url(settings.database_url)
        _engine = create_async_engine(
            url,
            echo=settings.db_echo,
            pool_pre_ping=settings.db_pool_pre_ping,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            connect_args={"ssl": _SSL_MODE},
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return an async session factory bound to the configured engine."""
    return async_sessionmaker(
        bind=get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )


async def dispose_engine() -> None:
    """Dispose the engine and release pooled connections. Idempotent."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
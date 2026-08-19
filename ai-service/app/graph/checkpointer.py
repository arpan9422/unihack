"""Redis-backed LangGraph checkpointer.

Reuses the existing ``REDIS_URL`` configuration — no separate Redis
client or configuration is created.  The checkpointer is an
``AsyncRedisSaver`` instance that must be used as an async context
manager (or explicitly set up / torn down).
"""
from typing import AsyncIterator, Optional

from langgraph.checkpoint.redis.aio import AsyncRedisSaver

from app.core.config import get_settings


async def create_checkpointer() -> AsyncRedisSaver:
    """Create and set up an ``AsyncRedisSaver`` backed by the dedicated Redis.

    The saver uses the same ``REDIS_URL`` already configured for the AI
    backend (``unihack-ai-redis`` on ``localhost:6380``).

    Returns a fully initialized saver ready to be passed to
    ``graph.compile(checkpointer=...)``.
    """
    settings = get_settings()
    saver = AsyncRedisSaver.from_conn_string(settings.redis_connection_url)
    # from_conn_string returns an async generator; we need the instance.
    # In 0.4.x it's an async context manager.
    async with saver as cp:
        # cp is now set up — but we need to return it, not use it inside
        # a context manager that closes on exit.  Instead, call setup
        # directly on a new instance.
        pass

    # Create and manually set up the saver.
    saver = AsyncRedisSaver(redis_url=settings.redis_connection_url)
    await saver.asetup()
    return saver


_checkpointer: Optional[AsyncRedisSaver] = None


async def get_checkpointer() -> AsyncRedisSaver:
    """Return a shared, lazily-created Redis checkpointer.

    Creates the saver once and reuses it across executions so the
    underlying Redis connection pool is not recreated per request.

    Returns:
        The shared AsyncRedisSaver instance.
    """
    global _checkpointer
    if _checkpointer is None:
        _checkpointer = await create_checkpointer()
    return _checkpointer


async def close_checkpointer(saver: AsyncRedisSaver) -> None:
    """Clean up the checkpointer (no-op for AsyncRedisSaver, but future-proof)."""
    # AsyncRedisSaver doesn't expose an explicit close; the underlying
    # Redis connections are managed by the shared client pool.
    pass

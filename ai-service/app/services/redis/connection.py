"""Async Redis connection and health check for the AI backend.

All Redis access goes through this module. Never instantiate
``redis.asyncio.Redis`` directly — future agents should import
``get_redis_client`` / ``check_redis_connection`` from here.

This Redis instance is DEDICATED to the Python AI backend and is
separate from the code-archaeology-redis container. It will later
support LangGraph checkpoints, short-term execution state, and
controlled temporary caching. It is NOT the persistent database.
"""
import logging
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

import redis.asyncio as aioredis

from app.core.config import RedisConfigurationError, get_settings

logger = logging.getLogger(__name__)

_client: Optional[aioredis.Redis] = None


def get_redis_client() -> aioredis.Redis:
    """Return the lazily created async Redis client.

    The client is created once from ``REDIS_URL`` and reused for the
    lifetime of the application. Importing this module never connects
    to Redis; the connection is established on first command (or
    explicitly via ``check_redis_connection``).
    """
    global _client
    if _client is None:
        settings = get_settings()
        url = settings.redis_connection_url
        _client = aioredis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=5,
        )
    return _client


async def close_redis_client() -> None:
    """Close the Redis client and release connections. Idempotent."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


@dataclass
class RedisCheckResult:
    """Clear success/failure result of a Redis connectivity check."""

    ok: bool
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


async def check_redis_connection() -> RedisCheckResult:
    """Ping the Redis server and return a clear result.

    Never raises; configuration and connectivity failures are reported
    through the result.
    """
    try:
        client = get_redis_client()
    except RedisConfigurationError as exc:
        return RedisCheckResult(ok=False, detail=str(exc))

    try:
        pong = await client.ping()
        if pong:
            return RedisCheckResult(ok=True, detail="PING succeeded")
        return RedisCheckResult(ok=False, detail="PING returned unexpected response")
    except Exception as exc:  # noqa: BLE001 — report any connectivity failure
        logger.warning("Redis connectivity check failed: %s", exc)
        return RedisCheckResult(ok=False, detail=f"PING failed: {exc}")

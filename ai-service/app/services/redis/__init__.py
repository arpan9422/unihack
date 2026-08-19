"""Centralized Redis connection layer for the AI backend.

All Redis access MUST go through this module. Never instantiate
``redis.asyncio.Redis`` directly — future agents should import
``get_redis_client`` / ``check_redis_connection`` from here.
"""
from app.services.redis.connection import (  # noqa: F401 — public API
    RedisCheckResult,
    check_redis_connection,
    close_redis_client,
    get_redis_client,
)
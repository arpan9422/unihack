"""Integration test against the real dedicated Redis container.

Skipped unless ``AI_SERVICE_RUN_INTEGRATION=1`` is set.

Run with:

    AI_SERVICE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_redis_live.py -v

The REDIS_URL must point to the dedicated AI backend Redis instance.
"""
import os

import pytest

from app.services.redis.connection import check_redis_connection, close_redis_client

RUN_INTEGRATION = os.getenv("AI_SERVICE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set AI_SERVICE_RUN_INTEGRATION=1 to run Redis integration tests",
)


@pytest.mark.asyncio(loop_scope="module")
async def test_ping_succeeds() -> None:
    result = await check_redis_connection()
    assert result.ok is True
    assert result.detail == "PING succeeded"


@pytest.fixture(scope="module", autouse=True)
def _close_redis_after_module():
    yield
    import asyncio
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        return
    try:
        loop.run_until_complete(close_redis_client())
    except RuntimeError:
        pass  # event loop already closed at teardown

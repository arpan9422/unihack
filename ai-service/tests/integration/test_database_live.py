"""Integration tests against the real Supabase PostgreSQL database.

These tests are skipped unless ``AI_SERVICE_RUN_INTEGRATION=1`` so that
normal unit test runs never require a live database.

Run with:

    AI_SERVICE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration -v

``DATABASE_URL`` must be configured (via .env or the environment) and
must point at the same Supabase database used by Spring Boot.

All tests share a single module-scoped event loop, matching production
(one uvicorn loop). The module-scoped engine must not cross loop
boundaries, otherwise its pooled asyncpg connections are bound to a
closed loop and fail with ``RuntimeError: Event loop is closed``.
"""
import asyncio
import os

import pytest

from app.db import database
from app.db.connect import check_database_connection
from app.db.schema import verify_known_tables

RUN_INTEGRATION = os.getenv("AI_SERVICE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set AI_SERVICE_RUN_INTEGRATION=1 to run database integration tests",
)


@pytest.fixture(scope="module", autouse=True)
def _dispose_engine_after_module() -> None:
    """Dispose the module-scoped engine on the module event loop.

    The tests share a module-scoped event loop, mirroring production's
    single uvicorn loop. Running disposal through ``loop.run_until_complete``
    keeps pooled asyncpg connections on the loop they were created on.
    """
    yield
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        return
    if database._engine is not None:
        loop.run_until_complete(database.dispose_engine())


@pytest.mark.asyncio(loop_scope="module")
async def test_select_1_succeeds() -> None:
    result = await check_database_connection()
    assert result.ok is True
    assert result.detail == "SELECT 1 succeeded"


@pytest.mark.asyncio(loop_scope="module")
async def test_known_tables_exist() -> None:
    result = await verify_known_tables()
    assert result.ok is True
    assert not result.missing_tables
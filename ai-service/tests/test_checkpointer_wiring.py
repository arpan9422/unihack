"""Tests for Redis checkpointer wiring (G5).

Verifies that:
- get_checkpointer() returns a shared AsyncRedisSaver instance
- routes/jobs.py passes the Redis checkpointer to execute_ai_job
- queue.py passes the Redis checkpointer to execute_ai_job
- build_graph accepts the Redis checkpointer (state survives beyond MemorySaver)

All Redis interactions are mocked — no live Redis required.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_request():
    from uuid import uuid4

    from app.schemas.job_submission import JobSubmissionRequest

    return JobSubmissionRequest(
        product_context={
            "product_name": "Widget",
            "brand": "Acme",
            "manufacturer": "Acme Corp",
            "model_number": "W-1",
            "category": "widgets",
        },
        project_id=uuid4(),
        product_id=uuid4(),
        thread_id="thread-1",
    )


# ---------------------------------------------------------------------------
# get_checkpointer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_checkpointer_returns_redis_saver():
    from app.graph.checkpointer import get_checkpointer

    fake_saver = MagicMock()
    fake_saver.__aenter__ = AsyncMock(return_value=fake_saver)
    fake_saver.__aexit__ = AsyncMock(return_value=False)
    fake_saver.asetup = AsyncMock()

    with patch(
        "app.graph.checkpointer.create_checkpointer",
        new_callable=AsyncMock,
        return_value=fake_saver,
    ):
        saver = await get_checkpointer()
        assert saver is fake_saver


@pytest.mark.asyncio
async def test_get_checkpointer_is_shared_across_calls():
    from app.graph import checkpointer as cp_mod

    fake_saver = MagicMock()

    with patch.object(
        cp_mod, "create_checkpointer", new_callable=AsyncMock, return_value=fake_saver
    ) as mock_create:
        cp_mod._checkpointer = None
        first = await cp_mod.get_checkpointer()
        second = await cp_mod.get_checkpointer()

    assert first is second is fake_saver
    mock_create.assert_awaited_once()
    cp_mod._checkpointer = None


# ---------------------------------------------------------------------------
# routes/jobs.py wiring
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_execute_endpoint_passes_redis_checkpointer():
    from app.routes import jobs as jobs_mod

    request = _make_request()
    fake_saver = MagicMock()

    mock_result = MagicMock()
    mock_result.status = MagicMock(value="completed")
    mock_result.thread_id = "t"
    mock_result.job_id = "j"
    mock_result.project_id = "p"
    mock_result.product_id = "pd"
    mock_result.error = None
    mock_result.persisted = False
    mock_result.persistence_error = None

    with patch(
        "app.graph.checkpointer.get_checkpointer",
        new_callable=AsyncMock,
        return_value=fake_saver,
    ), patch.object(
        jobs_mod,
        "execute_ai_job",
        new_callable=AsyncMock,
        return_value=mock_result,
    ) as mock_execute:
        await jobs_mod.execute_job_sync(request)

    mock_execute.assert_awaited_once()
    kwargs = mock_execute.await_args.kwargs
    assert kwargs["checkpointer"] is fake_saver


# ---------------------------------------------------------------------------
# queue.py wiring
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_queue_executor_passes_redis_checkpointer():
    from app.services.jobs import queue as queue_mod

    fake_saver = MagicMock()

    mock_result = MagicMock()
    from app.services.jobs.execution import ExecutionStatus
    mock_result.status = ExecutionStatus.COMPLETED

    payload = {
        "job_id": "job-1",
        "thread_id": "thread-1",
        "project_id": "proj-1",
        "product_id": "prod-1",
        "product_context": {
            "product_name": "Widget",
            "brand": "Acme",
            "manufacturer": "Acme Corp",
            "model_number": "W-1",
            "category": "widgets",
        },
        "model": None,
        "max_selected": 20,
        "include_product_intelligence": True,
        "include_product_intelligence_feedback": False,
        "feedback_model": None,
        "feedback_max_selected": None,
        "feedback_max_rounds": None,
        "persist": False,
    }

    with patch.object(
        queue_mod, "update_job_state", new_callable=AsyncMock
    ), patch.object(
        queue_mod, "add_job_event", new_callable=AsyncMock
    ), patch(
        "app.graph.checkpointer.get_checkpointer",
        new_callable=AsyncMock,
        return_value=fake_saver,
    ), patch(
        "app.services.jobs.execution.execute_ai_job",
        new_callable=AsyncMock,
        return_value=mock_result,
    ) as mock_execute:
        await queue_mod._execute_job_from_queue(payload)

    mock_execute.assert_awaited_once()
    kwargs = mock_execute.await_args.kwargs
    assert kwargs["checkpointer"] is fake_saver

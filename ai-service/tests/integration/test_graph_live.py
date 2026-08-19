"""Integration tests for LangGraph checkpoint persistence on real Redis.

Skipped unless ``AI_SERVICE_RUN_INTEGRATION=1`` is set.

Run with:

    AI_SERVICE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_graph_live.py -v

These tests use the dedicated AI backend Redis (``unihack-ai-redis``
on ``localhost:6380``) and verify that checkpoint data is actually
persisted — not just returned from memory.
"""
import os

import pytest
from langgraph.checkpoint.redis.aio import AsyncRedisSaver

from app.core.config import get_settings
from app.graph.graph import build_graph
from app.graph.state import GraphState

RUN_INTEGRATION = os.getenv("AI_SERVICE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set AI_SERVICE_RUN_INTEGRATION=1 to run LangGraph integration tests",
)


def _initial_state(thread_id: str) -> GraphState:
    return GraphState(
        thread_id=thread_id,
        stage="pending",
        message="not started",
        counter=0,
        history=[],
        job_id=None,
        project_id=None,
        product_id=None,
        environment=None,
        tags=None,
        selected_sources=None,
        evidence_items=None,
        evidence_status=None,
        evidence_error=None,
        total_sources=None,
        successful_sources=None,
        failed_sources=None,
        product_context=None,
        product_intelligence_result=None,
        product_intelligence_status=None,
        product_intelligence_error=None,
        product_intelligence_model=None,
        product_intelligence_max_selected=None,
    )


async def _create_checkpointer() -> AsyncRedisSaver:
    settings = get_settings()
    saver = AsyncRedisSaver(redis_url=settings.redis_connection_url)
    await saver.asetup()
    return saver


async def _get_channels(checkpointer, thread_id: str) -> dict:
    """Retrieve channel values from the checkpointer."""
    config = {"configurable": {"thread_id": thread_id}}
    result = await checkpointer.aget(config)
    if result is None:
        return {}
    if isinstance(result, dict):
        return result.get("channel_values", {})
    return result.checkpoint.get("channel_values", {})


@pytest.mark.asyncio(loop_scope="module")
async def test_full_execution_persists_to_redis():
    checkpointer = await _create_checkpointer()
    graph = build_graph(checkpointer=checkpointer)

    thread_id = "integration-full"
    result = await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )

    assert result["stage"] == "processed"
    assert result["counter"] == 2

    channels = await _get_channels(checkpointer, thread_id)
    assert channels["stage"] == "processed"
    assert channels["counter"] == 2


@pytest.mark.asyncio(loop_scope="module")
async def test_interrupt_resume_roundtrip_via_redis():
    checkpointer = await _create_checkpointer()
    graph = build_graph(checkpointer=checkpointer, interrupt_before_process=True)

    thread_id = "integration-interrupt"

    result = await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )
    assert result["stage"] == "initialized"
    assert result["counter"] == 1

    channels = await _get_channels(checkpointer, thread_id)
    assert channels["stage"] == "initialized"

    result2 = await graph.ainvoke(
        None,
        config={"configurable": {"thread_id": thread_id}},
    )
    assert result2["stage"] == "processed"
    assert result2["counter"] == 2


@pytest.mark.asyncio(loop_scope="module")
async def test_thread_isolation_in_redis():
    checkpointer = await _create_checkpointer()
    graph = build_graph(checkpointer=checkpointer)

    await graph.ainvoke(
        _initial_state("intg-thread-X"),
        config={"configurable": {"thread_id": "intg-thread-X"}},
    )

    state_y = _initial_state("intg-thread-Y")
    state_y["counter"] = 50
    await graph.ainvoke(
        state_y,
        config={"configurable": {"thread_id": "intg-thread-Y"}},
    )

    channels_x = await _get_channels(checkpointer, "intg-thread-X")
    channels_y = await _get_channels(checkpointer, "intg-thread-Y")

    assert channels_x["counter"] == 2
    assert channels_y["counter"] == 52
    assert channels_x["thread_id"] == "intg-thread-X"
    assert channels_y["thread_id"] == "intg-thread-Y"

"""Unit tests for the LangGraph checkpoint foundation.

These tests use an in-memory checkpointer for speed and isolation.
Integration tests in ``tests/integration/`` use the real Redis.
"""
import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.graph.graph import build_graph
from app.graph.state import GraphState


def _initial_state(thread_id: str = "test-thread") -> GraphState:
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


async def _get_channels(checkpointer, thread_id: str) -> dict:
    """Retrieve channel values from any checkpointer type."""
    config = {"configurable": {"thread_id": thread_id}}

    # MemorySaver.aget returns a dict; AsyncRedisSaver.aget returns a
    # CheckpointTuple (or None).  Normalise both to the channel_values dict.
    result = await checkpointer.aget(config)

    if result is None:
        return {}

    # MemorySaver returns a plain dict with 'channel_values' key
    if isinstance(result, dict):
        return result.get("channel_values", {})

    # CheckpointTuple has .checkpoint["channel_values"]
    return result.checkpoint.get("channel_values", {})


# ---------------------------------------------------------------------------
# Normal execution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_graph_executes_successfully():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    result = await graph.ainvoke(
        _initial_state(),
        config={"configurable": {"thread_id": "thread-normal"}},
    )

    assert result["stage"] == "processed"
    assert result["message"] == "Graph processing complete"
    assert result["counter"] == 2
    assert result["history"] == ["initialize", "process"]


@pytest.mark.asyncio
async def test_checkpoint_persisted_after_execution():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    thread_id = "thread-persist"
    await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )

    channels = await _get_channels(checkpointer, thread_id)
    assert channels is not None
    assert channels  # non-empty


@pytest.mark.asyncio
async def test_checkpoint_shows_completed_state():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    thread_id = "thread-state"
    result = await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )

    channels = await _get_channels(checkpointer, thread_id)
    assert channels["counter"] == 2
    assert result["counter"] == 2
    assert "initialize" in result["history"]
    assert "process" in result["history"]


# ---------------------------------------------------------------------------
# Interrupt / resume
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_interrupt_and_resume():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer, interrupt_before_process=True)

    thread_id = "thread-interrupt"

    # First execution — should stop BEFORE process node
    result = await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )

    assert result["stage"] == "initialized"
    assert result["counter"] == 1
    assert result["history"] == ["initialize"]

    # Verify checkpoint exists at the interrupt point
    channels = await _get_channels(checkpointer, thread_id)
    assert channels["stage"] == "initialized"

    # Resume — should continue from checkpoint and complete process
    result2 = await graph.ainvoke(
        None,
        config={"configurable": {"thread_id": thread_id}},
    )

    assert result2["stage"] == "processed"
    assert result2["counter"] == 2
    assert "initialize" in result2["history"]
    assert "process" in result2["history"]


@pytest.mark.asyncio
async def test_interrupted_checkpoint_preserves_state():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer, interrupt_before_process=True)

    thread_id = "thread-cp-preserve"
    await graph.ainvoke(
        _initial_state(thread_id),
        config={"configurable": {"thread_id": thread_id}},
    )

    channels = await _get_channels(checkpointer, thread_id)
    assert channels["stage"] == "initialized"
    assert channels["counter"] == 1


# ---------------------------------------------------------------------------
# Thread isolation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_different_threads_have_isolated_state():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    await graph.ainvoke(
        _initial_state("thread-A"),
        config={"configurable": {"thread_id": "thread-A"}},
    )

    state_b = _initial_state("thread-B")
    state_b["counter"] = 100
    await graph.ainvoke(
        state_b,
        config={"configurable": {"thread_id": "thread-B"}},
    )

    channels_a = await _get_channels(checkpointer, "thread-A")
    channels_b = await _get_channels(checkpointer, "thread-B")

    assert channels_a["counter"] == 2
    assert channels_b["counter"] == 102
    assert channels_a["thread_id"] == "thread-A"
    assert channels_b["thread_id"] == "thread-B"

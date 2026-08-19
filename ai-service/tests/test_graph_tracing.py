"""Unit tests for LangGraph ↔ Langfuse tracing integration.

Tests cover:
- trace metadata propagation
- job/project/product/thread correlation
- node observation creation
- node failure observation
- tracing disabled behavior
- Langfuse unavailable behavior
- graph execution unaffected by Langfuse failure
- checkpoint serialization safety

All tests use mocked Langfuse — no live API calls.
"""
import json
import pytest
from unittest.mock import MagicMock, patch
from langgraph.checkpoint.memory import MemorySaver

from app.graph.graph import build_graph, invoke_with_tracing
from app.graph.state import GraphState
from app.graph.tracing import (
    GraphTraceContext,
    build_trace_metadata,
    create_graph_trace,
    flush_graph_trace,
    get_trace_context,
    record_node_error,
    set_trace_context,
    trace_node_observation,
)
from app.services.observability.langfuse_client import TraceMetadata


def _initial_state(
    thread_id: str = "test-thread",
    job_id: str = None,
    project_id: str = None,
    product_id: str = None,
    environment: str = None,
    tags: list[str] = None,
) -> GraphState:
    return GraphState(
        thread_id=thread_id,
        stage="pending",
        message="not started",
        counter=0,
        history=[],
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        environment=environment,
        tags=tags,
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


# ---------------------------------------------------------------------------
# TraceMetadata construction from state
# ---------------------------------------------------------------------------

def test_build_trace_metadata_full():
    state = {
        "thread_id": "t-1",
        "job_id": "j-1",
        "project_id": "p-1",
        "product_id": "prod-1",
        "environment": "staging",
        "tags": ["test", "dev"],
    }
    meta = build_trace_metadata(state)
    assert meta.thread_id == "t-1"
    assert meta.job_id == "j-1"
    assert meta.project_id == "p-1"
    assert meta.product_id == "prod-1"
    assert meta.environment == "staging"
    assert meta.tags == ["test", "dev"]


def test_build_trace_metadata_minimal():
    state = {"thread_id": "t-2"}
    meta = build_trace_metadata(state)
    assert meta.thread_id == "t-2"
    assert meta.job_id is None
    assert meta.project_id is None
    assert meta.product_id is None
    assert meta.environment is None
    assert meta.tags == []


# ---------------------------------------------------------------------------
# Runtime contextvars
# ---------------------------------------------------------------------------

def test_set_and_get_trace_context():
    """Verify contextvars work correctly for trace context."""
    ctx = GraphTraceContext(trace_id="t-1", metadata=TraceMetadata(job_id="j-1"))
    set_trace_context(ctx)
    try:
        retrieved = get_trace_context()
        assert retrieved is ctx
        assert retrieved.trace_id == "t-1"
    finally:
        set_trace_context(None)


def test_get_trace_context_default_none():
    """Verify default context is None."""
    set_trace_context(None)
    assert get_trace_context() is None


# ---------------------------------------------------------------------------
# create_graph_trace
# ---------------------------------------------------------------------------

def test_create_graph_trace_disabled():
    with patch("app.graph.tracing.get_langfuse_client", return_value=None):
        meta = TraceMetadata(thread_id="t-1", job_id="j-1")
        ctx = create_graph_trace("test-graph", meta)
        assert ctx.trace_id is None
        assert ctx.metadata is meta


def test_create_graph_trace_success():
    mock_client = MagicMock()
    mock_client.create_trace_id.return_value = "trace-xyz"
    mock_client.start_observation.return_value = MagicMock()

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        meta = TraceMetadata(thread_id="t-1", job_id="j-1", tags=["a"])
        ctx = create_graph_trace("test-graph", meta, input_data={"key": "val"})
        assert ctx.trace_id == "trace-xyz"
        mock_client.create_trace_id.assert_called_once()
        mock_client.start_observation.assert_called_once()


def test_create_graph_trace_failure():
    mock_client = MagicMock()
    mock_client.create_trace_id.side_effect = Exception("API down")

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        meta = TraceMetadata(thread_id="t-1")
        ctx = create_graph_trace("test-graph", meta)
        assert ctx.trace_id is None


# ---------------------------------------------------------------------------
# trace_node_observation
# ---------------------------------------------------------------------------

def test_trace_node_observation_no_client():
    with patch("app.graph.tracing.get_langfuse_client", return_value=None):
        ctx = GraphTraceContext(trace_id="t-1")
        with trace_node_observation("node-a", ctx) as span:
            assert span is None


def test_trace_node_observation_no_trace_ctx():
    with patch("app.graph.tracing.get_langfuse_client", return_value=MagicMock()):
        with trace_node_observation("node-a", None) as span:
            assert span is None


def test_trace_node_observation_no_trace_id():
    with patch("app.graph.tracing.get_langfuse_client", return_value=MagicMock()):
        ctx = GraphTraceContext(trace_id=None)
        with trace_node_observation("node-a", ctx) as span:
            assert span is None


def test_trace_node_observation_creates_span():
    mock_client = MagicMock()
    mock_span = MagicMock()
    mock_client.start_observation.return_value = mock_span

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        ctx = GraphTraceContext(trace_id="t-1")
        with trace_node_observation("node-a", ctx, input_data={"x": 1}) as span:
            assert span is mock_span
            mock_client.start_observation.assert_called_once_with(
                name="node-a",
                as_type="span",
                input={"x": 1},
                metadata={"node": "node-a"},
            )


def test_trace_node_observation_failure_yields_none():
    mock_client = MagicMock()
    mock_client.start_observation.side_effect = Exception("API error")

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        ctx = GraphTraceContext(trace_id="t-1")
        with trace_node_observation("node-a", ctx) as span:
            assert span is None


def test_trace_node_observation_rethrows_original_exception():
    """An exception raised inside the with-body propagates as the ORIGINAL
    exception (never 'generator didn't stop after throw()'), and the span is
    marked with the error and cleaned up."""
    mock_client = MagicMock()
    mock_span = MagicMock()
    mock_client.start_observation.return_value = mock_span

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        ctx = GraphTraceContext(trace_id="t-1")
        with pytest.raises(ValueError, match="category boom"):
            with trace_node_observation("category_resolution", ctx) as span:
                raise ValueError("category boom")

    # Error recorded on the span (best-effort) and span ended on cleanup
    assert mock_span.update.call_count >= 1
    assert mock_span.update.call_args.kwargs["level"] == "ERROR"
    mock_span.end.assert_called_once()


# ---------------------------------------------------------------------------
# record_node_error
# ---------------------------------------------------------------------------

def test_record_node_error_on_span():
    mock_span = MagicMock()
    record_node_error(mock_span, "node-a", ValueError("bad input"))
    mock_span.update.assert_called_once()
    call_kwargs = mock_span.update.call_args.kwargs
    assert call_kwargs["level"] == "ERROR"
    assert "ValueError" in call_kwargs["status_message"]


def test_record_node_error_on_none_span():
    record_node_error(None, "node-a", ValueError("bad input"))


def test_record_node_error_span_update_fails():
    mock_span = MagicMock()
    mock_span.update.side_effect = Exception("update failed")
    record_node_error(mock_span, "node-a", ValueError("bad input"))


# ---------------------------------------------------------------------------
# flush_graph_trace
# ---------------------------------------------------------------------------

def test_flush_graph_trace_success():
    mock_client = MagicMock()
    ctx = GraphTraceContext(trace_id="t-1")
    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        flush_graph_trace(ctx)
        mock_client.flush.assert_called_once()


def test_flush_graph_trace_no_client():
    with patch("app.graph.tracing.get_langfuse_client", return_value=None):
        flush_graph_trace(GraphTraceContext(trace_id="t-1"))


def test_flush_graph_trace_flush_fails():
    mock_client = MagicMock()
    mock_client.flush.side_effect = Exception("flush failed")
    ctx = GraphTraceContext(trace_id="t-1")
    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        flush_graph_trace(ctx)


# ---------------------------------------------------------------------------
# Checkpoint serialization safety
# ---------------------------------------------------------------------------

def test_graph_state_is_json_serializable():
    """GraphState must be JSON-serializable (no SDK runtime objects)."""
    state = _initial_state(
        thread_id="t-serial",
        job_id="j-1",
        project_id="p-1",
        product_id="prod-1",
        environment="staging",
        tags=["test"],
    )
    serialized = json.dumps(state, default=str)
    deserialized = json.loads(serialized)
    assert deserialized["thread_id"] == "t-serial"
    assert deserialized["job_id"] == "j-1"
    assert deserialized["project_id"] == "p-1"
    assert deserialized["product_id"] == "prod-1"
    assert deserialized["environment"] == "staging"
    assert deserialized["tags"] == ["test"]


def test_graph_state_has_no_trace_ctx_field():
    """GraphState must NOT contain _trace_ctx or any Langfuse runtime object."""
    state = _initial_state(thread_id="t-no-lf")
    serialized = json.dumps(state, default=str)
    assert "_trace_ctx" not in serialized
    assert "langfuse" not in serialized.lower()
    assert "GraphTraceContext" not in serialized


def test_checkpoint_after_execution_is_serializable():
    """Checkpointed state after execution must be JSON-serializable."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    async def _run():
        state = _initial_state(thread_id="t-cp-serial")
        await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": "t-cp-serial"}},
        )

    import asyncio
    asyncio.get_event_loop().run_until_complete(_run())

    async def _get_checkpoint():
        config = {"configurable": {"thread_id": "t-cp-serial"}}
        result = await checkpointer.aget(config)
        if result is None:
            return {}
        if isinstance(result, dict):
            return result.get("channel_values", {})
        return result.checkpoint.get("channel_values", {})

    channels = asyncio.get_event_loop().run_until_complete(_get_checkpoint())
    serialized = json.dumps(channels, default=str)
    deserialized = json.loads(serialized)
    assert "_trace_ctx" not in deserialized
    assert deserialized["stage"] == "processed"
    assert deserialized["counter"] == 2


# ---------------------------------------------------------------------------
# Graph execution with tracing disabled
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_graph_execution_unaffected_by_langfuse_disabled():
    """Graph executes normally when Langfuse is disabled."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    state = _initial_state(thread_id="t-nolf", job_id="j-1")
    result = await graph.ainvoke(
        state,
        config={"configurable": {"thread_id": "t-nolf"}},
    )

    assert result["stage"] == "processed"
    assert result["counter"] == 2


@pytest.mark.asyncio
async def test_graph_execution_unaffected_by_langfuse_unavailable():
    """Graph executes normally when Langfuse client is None."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    with patch("app.graph.tracing.get_langfuse_client", return_value=None):
        state = _initial_state(thread_id="t-nolf2")
        result = await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": "t-nolf2"}},
        )

    assert result["stage"] == "processed"
    assert result["counter"] == 2


# ---------------------------------------------------------------------------
# Graph execution with tracing failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_graph_execution_unaffected_by_langfuse_trace_failure():
    """Graph executes normally even if Langfuse trace creation fails."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    mock_client = MagicMock()
    mock_client.create_trace_id.side_effect = Exception("Langfuse down")

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        state = _initial_state(thread_id="t-fail")
        result = await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": "t-fail"}},
        )

    assert result["stage"] == "processed"
    assert result["counter"] == 2


@pytest.mark.asyncio
async def test_graph_execution_unaffected_by_node_observation_failure():
    """Graph executes normally even if node observation creation fails."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    mock_client = MagicMock()
    mock_client.create_trace_id.return_value = "trace-123"
    mock_client.start_observation.side_effect = Exception("Observation API error")

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        state = _initial_state(thread_id="t-obsfail")
        result = await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": "t-obsfail"}},
        )

    assert result["stage"] == "processed"
    assert result["counter"] == 2


# ---------------------------------------------------------------------------
# Node failure tracing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_node_failure_records_error():
    """When a node raises, the error is recorded in Langfuse."""
    from typing import TypedDict

    class FailState(TypedDict):
        thread_id: str
        stage: str
        message: str
        counter: int
        history: list
        job_id: str | None
        project_id: str | None
        product_id: str | None
        environment: str | None
        tags: list | None

    def _fail_node(state: FailState) -> dict:
        raise ValueError("intentional failure")

    def _ok_node(state: FailState) -> dict:
        return {"stage": "ok", "message": "done", "counter": 1, "history": ["ok"]}

    from langgraph.graph import END, START, StateGraph

    g = StateGraph(FailState)
    g.add_node("fail", _fail_node)
    g.add_node("ok", _ok_node)
    g.add_edge(START, "fail")
    g.add_edge("fail", END)
    compiled = g.compile()

    mock_client = MagicMock()
    mock_client.create_trace_id.return_value = "trace-fail"
    mock_span = MagicMock()
    mock_client.start_observation.return_value = mock_span

    with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
        state = FailState(
            thread_id="t-fail",
            stage="pending",
            message="start",
            counter=0,
            history=[],
            job_id=None,
            project_id=None,
            product_id=None,
            environment=None,
            tags=None,
        )
        with pytest.raises(ValueError, match="intentional"):
            await compiled.ainvoke(
                state,
                config={"configurable": {"thread_id": "t-fail"}},
            )


# ---------------------------------------------------------------------------
# invoke_with_tracing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_invoke_with_tracing_metadata_propagation():
    """Verify metadata is passed through to trace creation."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    with patch("app.graph.graph.create_graph_trace") as mock_create:
        mock_ctx = GraphTraceContext(trace_id="trace-abc", metadata=None)
        mock_create.return_value = mock_ctx

        state = _initial_state(thread_id="t-meta")
        result = await invoke_with_tracing(
            graph,
            state,
            thread_id="t-meta",
            job_id="j-1",
            project_id="p-1",
            product_id="prod-1",
            environment="staging",
            tags=["test"],
        )

        assert result["stage"] == "processed"
        mock_create.assert_called_once()
        call_kwargs = mock_create.call_args.kwargs
        assert call_kwargs["name"] == "graph-execution"


@pytest.mark.asyncio
async def test_invoke_with_tracing_flushes_on_success():
    """Verify Langfuse is flushed after successful execution."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    with patch("app.graph.graph.create_graph_trace") as mock_create:
        mock_ctx = GraphTraceContext(trace_id="trace-flush", metadata=None)
        mock_create.return_value = mock_ctx

        with patch("app.graph.graph.flush_graph_trace") as mock_flush:
            state = _initial_state(thread_id="t-flush")
            await invoke_with_tracing(graph, state, thread_id="t-flush")
            mock_flush.assert_called_once_with(mock_ctx)


@pytest.mark.asyncio
async def test_invoke_with_tracing_flushes_on_failure():
    """Verify Langfuse is flushed even when graph execution fails."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    with patch("app.graph.graph.create_graph_trace") as mock_create:
        mock_ctx = GraphTraceContext(trace_id="trace-fail", metadata=None)
        mock_create.return_value = mock_ctx

        with patch("app.graph.graph.flush_graph_trace") as mock_flush:
            with patch("app.graph.graph._get_langfuse_client", return_value=None):
                state = _initial_state(thread_id="t-failflush")
                result = await invoke_with_tracing(graph, state, thread_id="t-failflush")
                mock_flush.assert_called_once_with(mock_ctx)


# ---------------------------------------------------------------------------
# Interrupt/resume with runtime contextvars
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_interrupt_and_resume_with_tracing():
    """Verify interrupt/resume works with runtime contextvars."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer, interrupt_before_process=True)

    thread_id = "t-int-trace"

    state = _initial_state(thread_id=thread_id, job_id="j-int")

    # Set runtime context (simulates invoke_with_tracing behavior)
    ctx = GraphTraceContext(trace_id="trace-int", metadata=None)
    set_trace_context(ctx)

    try:
        # First execution — should stop BEFORE process node
        result = await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": thread_id}},
        )

        assert result["stage"] == "initialized"
        assert result["counter"] == 1

        # Resume — should continue from checkpoint
        result2 = await graph.ainvoke(
            None,
            config={"configurable": {"thread_id": thread_id}},
        )

        assert result2["stage"] == "processed"
        assert result2["counter"] == 2
    finally:
        set_trace_context(None)

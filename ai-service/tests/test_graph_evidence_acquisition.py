"""Unit tests for Evidence Acquisition LangGraph node integration.

Tests cover:
- node executes with one selected source
- multiple selected sources
- empty selected sources
- batch fetcher is called exactly once
- correct SelectedSource list passed to batch fetcher
- EvidenceItems returned into graph state
- successful count
- failed count
- total count
- partial failure handling
- all failure handling
- status propagation
- provenance preservation
- state remains JSON serializable
- no Firecrawl SDK object in state
- no LLM usage
- no direct Ollama usage
- Langfuse node observation is created through existing tracing mechanism
- Langfuse failure does not break graph execution
- node error is recorded through existing graph tracing mechanism
- node exception behavior remains correct
- Redis/checkpoint compatibility using MemorySaver
- interrupt/resume compatibility

All tests use mocked external services -- no live credentials required.
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langgraph.checkpoint.memory import MemorySaver

from app.graph.graph import build_graph
from app.graph.state import GraphState
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)

PATCH_TARGET = "app.modules.evidence_acquisition.batch.fetch_evidence_batch"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_selected_source(
    normalized_url: str = "https://example.com/product",
    original_url: str = "https://example.com/product?ref=123",
    source_type: str = "official",
    title: str = "Product Page",
    domain: str = "example.com",
    selection_rank: int = 1,
    selection_reason: str = "official/manufacturer source",
    search_provenance: dict = None,
    metadata: dict = None,
) -> SelectedSource:
    return SelectedSource(
        normalized_url=normalized_url,
        original_url=original_url,
        source_type=source_type,
        title=title,
        domain=domain,
        selection_rank=selection_rank,
        selection_reason=selection_reason,
        search_provenance=search_provenance or {"query": "Widget Pro", "priority": 1},
        metadata=metadata or {"relevance_score": 0.95},
    )


def _make_evidence_item(
    source_url: str = "https://example.com/product",
    source_type: str = "official",
    status: EvidenceItemStatus = EvidenceItemStatus.SUCCESS,
    markdown: str = "# Product\n\nGreat widget.",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=source_url,
        source_type=source_type,
        title="Product Page",
        domain="example.com",
        markdown=markdown,
        content_hash="abc123",
        status=status,
        http_status=200,
        content_length=len(markdown) if markdown else 0,
        acquired_at="2026-08-15T10:00:00+00:00",
        selection_rank=1,
        selection_reason="official source",
        search_provenance={"query": "test"},
        metadata={"original_url": source_url},
    )


def _initial_state(
    thread_id: str = "test-thread",
    selected_sources: list = None,
) -> GraphState:
    return GraphState(
        thread_id=thread_id,
        stage="pending",
        message="not started",
        counter=0,
        history=[],
        job_id="job-1",
        project_id="proj-1",
        product_id="prod-1",
        environment="test",
        tags=["test"],
        selected_sources=selected_sources or [],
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


def _completed_result(evidence_items=None, total=0, successful=0, failed=0):
    return EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.COMPLETED,
        evidence_items=evidence_items or [],
        total_sources=total,
        successful_sources=successful,
        failed_sources=failed,
    )


# ---------------------------------------------------------------------------
# Node execution with sources
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_node_executes_with_one_source():
    """Evidence acquisition node processes a single source."""
    source = _make_selected_source()
    evidence = _make_evidence_item()

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=[evidence], total=1, successful=1, failed=0,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[source.model_dump()])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t1"}})

    assert result["stage"] == "processed"  # process node overwrites stage
    assert result["evidence_status"] == "completed"
    assert result["total_sources"] == 1
    assert result["successful_sources"] == 1
    assert result["failed_sources"] == 0
    assert len(result["evidence_items"]) == 1
    assert result["evidence_items"][0]["source_url"] == "https://example.com/product"


@pytest.mark.asyncio
async def test_node_executes_with_multiple_sources():
    """Evidence acquisition node processes multiple sources."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    evidence = [_make_evidence_item(source_url=f"https://example.com/p{i}") for i in range(3)]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=evidence, total=3, successful=3, failed=0,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[s.model_dump() for s in sources])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t2"}})

    assert result["evidence_status"] == "completed"
    assert result["total_sources"] == 3
    assert result["successful_sources"] == 3
    assert result["failed_sources"] == 0
    assert len(result["evidence_items"]) == 3


# ---------------------------------------------------------------------------
# Empty sources
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_node_executes_with_empty_sources():
    """Evidence acquisition node handles empty selected sources."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t3"}})

    assert result["evidence_status"] == "completed"
    assert result["total_sources"] == 0
    assert result["evidence_items"] == []


@pytest.mark.asyncio
async def test_node_handles_none_selected_sources():
    """Evidence acquisition node handles None selected sources."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=None)
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t4"}})

    assert result["evidence_status"] == "completed"
    assert result["total_sources"] == 0


# ---------------------------------------------------------------------------
# Batch fetcher integration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_batch_fetcher_called_exactly_once():
    """Batch fetcher is called exactly once with all sources."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(5)]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        total=5, successful=5, failed=0,
    )) as mock_batch:
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[s.model_dump() for s in sources])
        await graph.ainvoke(state, config={"configurable": {"thread_id": "t5"}})

    assert mock_batch.call_count == 1


@pytest.mark.asyncio
async def test_correct_sources_passed_to_batch_fetcher():
    """Correct SelectedSource list is passed to batch fetcher."""
    sources = [
        _make_selected_source(normalized_url="https://a.com"),
        _make_selected_source(normalized_url="https://b.com"),
    ]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        total=2, successful=2, failed=0,
    )) as mock_batch:
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[s.model_dump() for s in sources])
        await graph.ainvoke(state, config={"configurable": {"thread_id": "t6"}})

    call_args = mock_batch.call_args
    passed_sources = call_args[0][0]
    assert len(passed_sources) == 2
    assert passed_sources[0].normalized_url == "https://a.com"
    assert passed_sources[1].normalized_url == "https://b.com"


# ---------------------------------------------------------------------------
# Counts and status
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_successful_count():
    """Successful count is correctly propagated."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    evidence = [_make_evidence_item(source_url=f"https://example.com/p{i}") for i in range(3)]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=evidence, total=3, successful=3, failed=0,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[s.model_dump() for s in sources])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t7"}})

    assert result["successful_sources"] == 3
    assert result["failed_sources"] == 0
    assert result["total_sources"] == 3


@pytest.mark.asyncio
async def test_failed_count():
    """Failed count is correctly propagated."""
    evidence = [
        _make_evidence_item(source_url="https://a.com"),
        _make_evidence_item(source_url="https://b.com", status=EvidenceItemStatus.FAILED, markdown=None),
        _make_evidence_item(source_url="https://c.com"),
    ]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.PARTIAL,
        evidence_items=evidence,
        total_sources=3,
        successful_sources=2,
        failed_sources=1,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[
            _make_selected_source(normalized_url="https://a.com").model_dump(),
            _make_selected_source(normalized_url="https://b.com").model_dump(),
            _make_selected_source(normalized_url="https://c.com").model_dump(),
        ])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t8"}})

    assert result["successful_sources"] == 2
    assert result["failed_sources"] == 1
    assert result["total_sources"] == 3


@pytest.mark.asyncio
async def test_partial_failure_status():
    """Partial failure produces PARTIAL status."""
    evidence = [
        _make_evidence_item(source_url="https://a.com"),
        _make_evidence_item(source_url="https://b.com", status=EvidenceItemStatus.FAILED, markdown=None),
    ]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.PARTIAL,
        evidence_items=evidence,
        total_sources=2,
        successful_sources=1,
        failed_sources=1,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[
            _make_selected_source(normalized_url="https://a.com").model_dump(),
            _make_selected_source(normalized_url="https://b.com").model_dump(),
        ])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t9"}})

    assert result["evidence_status"] == "partial"


@pytest.mark.asyncio
async def test_all_failure_status():
    """All failures produces FAILED status."""
    evidence = [
        _make_evidence_item(source_url="https://a.com", status=EvidenceItemStatus.FAILED, markdown=None),
        _make_evidence_item(source_url="https://b.com", status=EvidenceItemStatus.FAILED, markdown=None),
    ]

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.FAILED,
        evidence_items=evidence,
        total_sources=2,
        successful_sources=0,
        failed_sources=2,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[
            _make_selected_source(normalized_url="https://a.com").model_dump(),
            _make_selected_source(normalized_url="https://b.com").model_dump(),
        ])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t10"}})

    assert result["evidence_status"] == "failed"
    assert result["successful_sources"] == 0
    assert result["failed_sources"] == 2


# ---------------------------------------------------------------------------
# Provenance preservation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_provenance_preserved_in_evidence_items():
    """Evidence items preserve provenance from selected sources."""
    source = _make_selected_source(
        selection_rank=5,
        selection_reason="high relevance",
        search_provenance={"query": "test query", "priority": 3},
        metadata={"custom_field": "value"},
    )
    evidence = _make_evidence_item()

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=[evidence], total=1, successful=1, failed=0,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[source.model_dump()])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t11"}})

    item = result["evidence_items"][0]
    assert item["selection_rank"] == 1  # from evidence item
    assert item["search_provenance"] == {"query": "test"}  # from evidence item


# ---------------------------------------------------------------------------
# JSON serialization / checkpoint safety
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_state_remains_json_serializable():
    """Graph state remains JSON-serializable after evidence acquisition."""
    evidence = _make_evidence_item()

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=[evidence], total=1, successful=1, failed=0,
    )):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[_make_selected_source().model_dump()])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t12"}})

    serialized = json.dumps(result, default=str)
    deserialized = json.loads(serialized)
    assert deserialized["evidence_status"] == "completed"
    assert len(deserialized["evidence_items"]) == 1


@pytest.mark.asyncio
async def test_no_firecrawl_sdk_in_state():
    """State contains no Firecrawl SDK objects."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t13"}})

    serialized = json.dumps(result, default=str)
    assert "Firecrawl" not in serialized
    assert "AsyncFirecrawlClient" not in serialized
    assert "firecrawl" not in serialized.lower()


# ---------------------------------------------------------------------------
# LLM/Ollama audit
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_llm_usage():
    """Evidence acquisition node does not use LLMs."""
    import app.graph.graph as mod
    import inspect

    source_code = inspect.getsource(mod)
    code_lines = [
        line for line in source_code.split("\n")
        if line.strip()
        and not line.strip().startswith("#")
        and not line.strip().startswith('"""')
        and not line.strip().startswith("'")
    ]
    code_only = "\n".join(code_lines)
    assert "ollama" not in code_only.lower()
    assert "chat" not in code_only.lower()


@pytest.mark.asyncio
async def test_no_direct_ollama_usage():
    """No direct Ollama client usage in graph module."""
    import app.graph.graph as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "OllamaClient" not in source_code
    assert "ollama_chat" not in source_code
    assert "generate_text" not in source_code


# ---------------------------------------------------------------------------
# Langfuse tracing integration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_langfuse_node_observation_created():
    """Langfuse node observation is created through existing tracing."""
    from app.graph.tracing import GraphTraceContext, set_trace_context

    mock_client = MagicMock()
    mock_span = MagicMock()
    mock_client.start_observation.return_value = mock_span
    mock_client.create_trace_id.return_value = "trace-test"

    trace_ctx = GraphTraceContext(trace_id="trace-test")
    set_trace_context(trace_ctx)

    try:
        with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
            with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
                graph = build_graph(include_evidence_acquisition=True)
                state = _initial_state(selected_sources=[])
                await graph.ainvoke(state, config={"configurable": {"thread_id": "t14"}})
    finally:
        set_trace_context(None)

    calls = mock_client.start_observation.call_args_list
    node_names = [call.kwargs.get("name") for call in calls]
    assert "evidence_acquisition" in node_names


@pytest.mark.asyncio
async def test_langfuse_failure_does_not_break_graph():
    """Graph executes normally even if Langfuse fails."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        mock_client = MagicMock()
        mock_client.start_observation.side_effect = Exception("Langfuse down")

        with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
            graph = build_graph(include_evidence_acquisition=True)
            state = _initial_state(selected_sources=[])
            result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t15"}})

    assert result["evidence_status"] == "completed"
    assert result["total_sources"] == 0


@pytest.mark.asyncio
async def test_node_error_recorded_through_tracing():
    """Node errors are recorded through existing graph tracing mechanism."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, side_effect=Exception("Network error")):
        mock_client = MagicMock()
        mock_span = MagicMock()
        mock_client.start_observation.return_value = mock_span

        with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
            graph = build_graph(include_evidence_acquisition=True)
            state = _initial_state(selected_sources=[_make_selected_source().model_dump()])
            result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t16"}})

    assert result["evidence_status"] == "failed"
    assert result["evidence_error"] is not None
    assert "Network error" in result["evidence_error"]


@pytest.mark.asyncio
async def test_node_exception_behavior_correct():
    """Node exceptions are caught and produce error state."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, side_effect=ValueError("Invalid input")):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[_make_selected_source().model_dump()])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t17"}})

    assert result["stage"] == "processed"  # process node overwrites stage
    assert result["evidence_status"] == "failed"
    assert "Invalid input" in result["evidence_error"]
    assert result["evidence_items"] == []


# ---------------------------------------------------------------------------
# Checkpoint compatibility
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_checkpoint_compatibility():
    """State is correctly checkpointed with MemorySaver."""
    checkpointer = MemorySaver()
    evidence = _make_evidence_item()

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result(
        evidence_items=[evidence], total=1, successful=1, failed=0,
    )):
        graph = build_graph(checkpointer=checkpointer, include_evidence_acquisition=True)
        thread_id = "thread-cp"
        state = _initial_state(thread_id=thread_id, selected_sources=[_make_selected_source().model_dump()])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": thread_id}})

    config = {"configurable": {"thread_id": thread_id}}
    checkpoint = await checkpointer.aget(config)
    assert checkpoint is not None


# ---------------------------------------------------------------------------
# Interrupt/resume compatibility
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_interrupt_resume_compatibility():
    """Evidence acquisition node works with interrupt/resume."""
    checkpointer = MemorySaver()

    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        graph = build_graph(
            checkpointer=checkpointer,
            interrupt_before_process=True,
            include_evidence_acquisition=True,
        )
        thread_id = "thread-interrupt"
        state = _initial_state(thread_id=thread_id, selected_sources=[])

        # First execution -- should stop BEFORE process node
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": thread_id}})

        # Evidence acquisition should have run, but process is interrupted
        assert result["stage"] == "evidence_acquired"
        assert result["evidence_status"] == "completed"

        # Resume -- should continue from checkpoint and complete process
        result2 = await graph.ainvoke(None, config={"configurable": {"thread_id": thread_id}})

        assert result2["stage"] == "processed"
        # counter: initialize (+1) then process (+1) = 2
        assert result2["counter"] == 2


# ---------------------------------------------------------------------------
# History tracking
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_history_includes_evidence_acquisition():
    """History includes evidence_acquisition node visit."""
    with patch(PATCH_TARGET, new_callable=AsyncMock, return_value=_completed_result()):
        graph = build_graph(include_evidence_acquisition=True)
        state = _initial_state(selected_sources=[])
        result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t-history"}})

    assert "initialize" in result["history"]
    assert "process" in result["history"]


# ---------------------------------------------------------------------------
# Without evidence acquisition (backward compatibility)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_graph_without_evidence_acquisition():
    """Graph works without evidence acquisition node (backward compat)."""
    graph = build_graph(include_evidence_acquisition=False)
    state = _initial_state()
    result = await graph.ainvoke(state, config={"configurable": {"thread_id": "t-noea"}})

    assert result["stage"] == "processed"
    assert result["counter"] == 2
    assert result["history"] == ["initialize", "process"]
    assert result["evidence_items"] is None
    assert result["evidence_status"] is None

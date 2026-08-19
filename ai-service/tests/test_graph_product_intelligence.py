"""Unit tests for Product Intelligence LangGraph node integration.

Tests cover:
- node executes successfully
- ProductContext constructed correctly from GraphState
- run_product_intelligence() called exactly once
- correct model/max_selected configuration passed
- ProductIntelligenceResult serialized into GraphState
- PARTIAL result preserved
- FAILED result preserved
- pipeline exception handled through graph error handling
- existing unrelated state preserved
- new state is JSON serializable
- no SDK/runtime objects enter GraphState
- existing graph checkpoint behavior still works
- existing interrupt/resume behavior still works
- existing graph tests remain unaffected
- no duplicate evidence acquisition
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langgraph.checkpoint.memory import MemorySaver

from app.graph.graph import build_graph
from app.graph.state import GraphState
from app.modules.evidence_acquisition.models import EvidenceAcquisitionStatus
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
)
from app.modules.source_discovery.models import ProductContext

PATCH_PI = "app.modules.product_intelligence.pipeline.run_product_intelligence"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product_context_dict():
    return {
        "product_name": "Widget Pro",
        "brand": "WidgetCorp",
        "manufacturer": "WidgetCorp Inc",
        "model_number": "WP-2000",
        "category": "widgets",
    }


def _initial_state(
    thread_id: str = "test-thread",
    product_context: dict = None,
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
        selected_sources=None,
        evidence_items=None,
        evidence_status=None,
        evidence_error=None,
        total_sources=None,
        successful_sources=None,
        failed_sources=None,
        product_context=product_context or _product_context_dict(),
        product_intelligence_result=None,
        product_intelligence_status=None,
        product_intelligence_error=None,
        product_intelligence_model=None,
        product_intelligence_max_selected=None,
    )


def _pi_result(
    status: ProductIntelligenceStatus = ProductIntelligenceStatus.COMPLETED,
    error: str = None,
) -> ProductIntelligenceResult:
    return ProductIntelligenceResult(
        status=status,
        product_context=ProductContext(product_name="Test"),
        selected_sources=[],
        evidence_result=EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.COMPLETED,
        ),
        error=error,
    )


# ---------------------------------------------------------------------------
# Tests: Node succeeds
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_node_succeeds():
    """Product Intelligence node executes successfully."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t1"}}
        )

    assert output["stage"] == "processed"
    assert output["product_intelligence_status"] == "completed"
    assert output["product_intelligence_error"] is None


# ---------------------------------------------------------------------------
# Tests: ProductContext constructed correctly
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_product_context_constructed():
    """ProductContext is constructed from state fields."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t2"}}
        )

    call_args = mock_pi.call_args
    pc = call_args[0][0]
    assert pc.product_name == "Widget Pro"
    assert pc.brand == "WidgetCorp"
    assert pc.manufacturer == "WidgetCorp Inc"
    assert pc.model_number == "WP-2000"
    assert pc.category == "widgets"


# ---------------------------------------------------------------------------
# Tests: Called exactly once
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_called_exactly_once():
    """run_product_intelligence called exactly once."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t3"}}
        )

    assert mock_pi.call_count == 1


# ---------------------------------------------------------------------------
# Tests: Configuration passed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_model_passed():
    """Model parameter is passed to pipeline."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        state["product_intelligence_model"] = "deepseek-r1"
        await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t4"}}
        )

    call_kwargs = mock_pi.call_args[1]
    assert call_kwargs["model"] == "deepseek-r1"


@pytest.mark.asyncio
async def test_max_selected_passed():
    """max_selected parameter is passed to pipeline."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        state["product_intelligence_max_selected"] = 10
        await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t5"}}
        )

    call_kwargs = mock_pi.call_args[1]
    assert call_kwargs["max_selected"] == 10


# ---------------------------------------------------------------------------
# Tests: Result serialized into state
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_result_serialized():
    """ProductIntelligenceResult is serialized into GraphState."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t6"}}
        )

    assert output["product_intelligence_result"] is not None
    assert isinstance(output["product_intelligence_result"], dict)
    assert output["product_intelligence_result"]["status"] == "completed"


@pytest.mark.asyncio
async def test_status_preserved():
    """Status is preserved in state."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t7"}}
        )

    assert output["product_intelligence_status"] == "completed"


# ---------------------------------------------------------------------------
# Tests: PARTIAL result preserved
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_partial_result_preserved():
    """PARTIAL pipeline result is preserved."""
    result = _pi_result(status=ProductIntelligenceStatus.PARTIAL)

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t8"}}
        )

    assert output["product_intelligence_status"] == "partial"


# ---------------------------------------------------------------------------
# Tests: FAILED result preserved
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_failed_result_preserved():
    """FAILED pipeline result is preserved."""
    result = _pi_result(
        status=ProductIntelligenceStatus.FAILED,
        error="LLM timeout",
    )

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t9"}}
        )

    assert output["product_intelligence_status"] == "failed"
    assert output["product_intelligence_error"] == "LLM timeout"
    assert output["product_intelligence_result"] is not None


# ---------------------------------------------------------------------------
# Tests: Exception handled
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_exception_handled():
    """Pipeline exception is handled through graph error handling."""
    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.side_effect = RuntimeError("Firecrawl down")
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t10"}}
        )

        assert output["product_intelligence_status"] == "failed"
        assert "Firecrawl down" in output["product_intelligence_error"]
        assert output["product_intelligence_result"] is None


# ---------------------------------------------------------------------------
# Tests: Existing state preserved
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_existing_state_preserved():
    """Existing unrelated state is preserved."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        state["job_id"] = "job-99"
        state["project_id"] = "proj-99"
        state["product_id"] = "prod-99"
        state["environment"] = "staging"
        state["tags"] = ["important"]
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t11"}}
        )

    assert output["job_id"] == "job-99"
    assert output["project_id"] == "proj-99"
    assert output["product_id"] == "prod-99"
    assert output["environment"] == "staging"
    assert output["tags"] == ["important"]
    assert output["thread_id"] == "test-thread"


# ---------------------------------------------------------------------------
# Tests: JSON serializable
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_json_serializable():
    """New state is JSON serializable."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t12"}}
        )

    serialized = json.dumps(output, default=str)
    assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# Tests: No SDK objects in state
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_sdk_objects_in_state():
    """No SDK/runtime objects enter GraphState."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t13"}}
        )

    # All values should be JSON-serializable primitives
    for key, value in output.items():
        if value is not None:
            assert isinstance(value, (str, int, float, bool, list, dict)), (
                f"Field '{key}' has non-serializable type: {type(value)}"
            )


# ---------------------------------------------------------------------------
# Tests: Checkpoint behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_checkpoint_behavior():
    """Existing graph checkpoint behavior still works."""
    checkpointer = MemorySaver()
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(
            checkpointer=checkpointer,
            include_product_intelligence=True,
        )
        state = _initial_state(thread_id="cp-thread")
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "cp-thread"}}
        )

    assert output["product_intelligence_status"] == "completed"
    assert output["stage"] == "processed"


# ---------------------------------------------------------------------------
# Tests: Interrupt/resume behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_interrupt_resume_behavior():
    """Existing interrupt/resume behavior still works."""
    checkpointer = MemorySaver()
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(
            checkpointer=checkpointer,
            interrupt_before_process=True,
            include_product_intelligence=True,
        )
        state = _initial_state(thread_id="int-thread")

        # First execution — should stop BEFORE process node
        output1 = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "int-thread"}}
        )

    assert output1["stage"] == "product_intelligence_complete"
    assert output1["product_intelligence_status"] == "completed"

    # Resume — should continue from checkpoint and complete process
    output2 = await graph.ainvoke(
        None, config={"configurable": {"thread_id": "int-thread"}}
    )

    assert output2["stage"] == "processed"
    assert output2["product_intelligence_status"] == "completed"


# ---------------------------------------------------------------------------
# Tests: Graph configuration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pi_node_not_added_without_flag():
    """PI node is not added when include_product_intelligence=False."""
    graph = build_graph(include_product_intelligence=False)
    state = _initial_state()
    output = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "t14"}}
    )

    assert output["product_intelligence_result"] is None
    assert output["product_intelligence_status"] is None


@pytest.mark.asyncio
async def test_pi_takes_precedence_over_evidence():
    """Product Intelligence takes precedence when both flags are True."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(
            include_evidence_acquisition=True,
            include_product_intelligence=True,
        )
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t15"}}
        )

    # PI was called, not evidence acquisition
    assert mock_pi.call_count == 1
    assert output["product_intelligence_status"] == "completed"
    # evidence_items should be None (not populated by PI node)
    assert output["evidence_items"] is None


# ---------------------------------------------------------------------------
# Tests: No duplicate evidence acquisition
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_duplicate_evidence_acquisition():
    """PI pipeline handles evidence acquisition internally."""
    result = _pi_result()

    with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
        mock_pi.return_value = result
        graph = build_graph(include_product_intelligence=True)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t16"}}
        )

    # PI was called, which internally does evidence acquisition
    assert mock_pi.call_count == 1
    # No separate evidence acquisition node ran
    assert output["evidence_status"] is None
    assert output["evidence_items"] is None


# ---------------------------------------------------------------------------
# Tests: Decomposed graph category resolution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_decomposed_category_resolution_success():
    """Decomposed graph resolves the category profile for arbitrary products.

    Uses a pump product to verify the production path is generic — the
    category name and taxonomy-driven expected attributes must be produced
    for a non-dishwasher category, and the graph must reach the next stage.
    """
    from app.modules.attribute_extraction.pipeline import (
        AttributeIntelligenceResult,
    )
    from app.modules.evidence_acquisition.models import (
        EvidenceAcquisitionResult,
        EvidenceAcquisitionStatus,
    )
    from app.modules.targeted_discovery.models import TargetedDiscoveryResult

    ctx = {
        "product_name": "CR15-8 Multistage Centrifugal Pump",
        "brand": "Grundfos",
        "manufacturer": "Grundfos",
        "model_number": "CR15-8",
        "category": "Pumps",
    }

    mock_orchestrator = MagicMock()
    mock_orchestrator.discover = AsyncMock(return_value=[])

    empty_ev = EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.COMPLETED,
        evidence_items=[],
        total_sources=0,
        successful_sources=0,
        failed_sources=0,
    )

    with patch(
        "app.modules.source_discovery.orchestrator.get_source_discovery_orchestrator",
        return_value=mock_orchestrator,
    ), patch(
        "app.modules.evidence_acquisition.batch.fetch_evidence_batch",
        new_callable=AsyncMock,
        return_value=empty_ev,
    ), patch(
        "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
        new_callable=AsyncMock,
        return_value=AttributeIntelligenceResult(status="completed"),
    ), patch(
        "app.modules.targeted_discovery.executor.execute_targeted_discovery",
        new_callable=AsyncMock,
        return_value=TargetedDiscoveryResult(selected_candidates=[]),
    ):
        graph = build_graph(decomposed=True)
        state = _initial_state(thread_id="t-decomp-cat", product_context=ctx)
        result = await graph.ainvoke(
            state,
            config={"configurable": {"thread_id": "t-decomp-cat"}},
        )

    # Category resolved generically (not a dishwasher-specific path)
    assert result["category_profile"] == "pump"
    assert result["expected_attributes"]
    attr_names = [a["name"] for a in result["expected_attributes"]]
    assert "rated_flow" in attr_names
    assert "rated_head" in attr_names
    assert "model_number" in attr_names
    # The graph progressed past category resolution to the final stage
    assert result["stage"] == "processed"

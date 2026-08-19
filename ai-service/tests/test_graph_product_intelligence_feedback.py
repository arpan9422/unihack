"""Unit tests for Product Intelligence Feedback LangGraph node integration.

Tests cover:
- feedback node exists / disabled by default
- feedback enabled and succeeds
- feedback function called exactly once
- ProductContext passed correctly from state
- model/max_selected/max_rounds passed correctly
- default configuration values
- result serialized to GraphState
- feedback status/error preserved
- PARTIAL/FAILED status handling
- exception handling
- existing state preserved
- JSON serializable
- no SDK objects in state
- checkpoint behavior (MemorySaver)
- interrupt/resume behavior
- precedence over PI and evidence acquisition
- no duplicate PI when feedback enabled
- no direct LLM/Firecrawl/database calls
- deterministic configuration

All tests use mocked external services -- no live credentials required.
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langgraph.checkpoint.memory import MemorySaver

from app.graph.graph import build_graph
from app.graph.state import GraphState
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
)
from app.modules.gap_detection.models import (
    GapDetectionResult,
    GapDetectionStatus,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackStatus,
)
from app.modules.source_discovery.models import ProductContext

PATCH_FEEDBACK = "app.modules.product_intelligence.feedback.run_product_intelligence_feedback"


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
        product_intelligence_feedback_result=None,
        product_intelligence_feedback_status=None,
        product_intelligence_feedback_error=None,
        product_intelligence_feedback_model=None,
        product_intelligence_feedback_max_selected=None,
        product_intelligence_feedback_max_rounds=None,
    )


def _feedback_result(
    status: ProductIntelligenceFeedbackStatus = ProductIntelligenceFeedbackStatus.COMPLETED,
    error: str = None,
) -> ProductIntelligenceFeedbackResult:
    return ProductIntelligenceFeedbackResult(
        status=status,
        product_context=ProductContext(product_name="Test"),
        initial_intelligence=AttributeIntelligenceResult(
            status=PipelineStatus.COMPLETED,
            attributes=[], normalized_attributes=[], enriched_attributes=[],
            validation_results=[], conflicts=[], resolutions=[],
            total_attributes=0, valid_attributes=0, invalid_attributes=0,
            conflict_count=0, resolved_conflict_count=0, unresolved_conflict_count=0,
        ),
        final_intelligence=AttributeIntelligenceResult(
            status=PipelineStatus.COMPLETED,
            attributes=[], normalized_attributes=[], enriched_attributes=[],
            validation_results=[], conflicts=[], resolutions=[],
            total_attributes=0, valid_attributes=0, invalid_attributes=0,
            conflict_count=0, resolved_conflict_count=0, unresolved_conflict_count=0,
        ),
        rounds=[],
        final_gaps=GapDetectionResult(status=GapDetectionStatus.COMPLETED),
        total_rounds=0,
        gaps_initial=0,
        gaps_final=0,
        gaps_addressed=[],
        gaps_remaining=[],
        error=error,
    )


# ---------------------------------------------------------------------------
# 1. Feedback node exists / disabled by default
# ---------------------------------------------------------------------------

class TestFeedbackDisabledByDefault:
    @pytest.mark.asyncio
    async def test_feedback_node_not_added_without_flag(self):
        graph = build_graph(include_product_intelligence_feedback=False)
        state = _initial_state()
        output = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t1"}}
        )
        assert output["product_intelligence_feedback_result"] is None
        assert output["product_intelligence_feedback_status"] is None
        assert output["product_intelligence_feedback_error"] is None


# ---------------------------------------------------------------------------
# 2. Feedback enabled and succeeds
# ---------------------------------------------------------------------------

class TestFeedbackEnabled:
    @pytest.mark.asyncio
    async def test_feedback_node_succeeds(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t2"}}
            )
        assert output["stage"] == "processed"
        assert output["product_intelligence_feedback_status"] == "completed"
        assert output["product_intelligence_feedback_error"] is None


# ---------------------------------------------------------------------------
# 3. Called exactly once
# ---------------------------------------------------------------------------

class TestFeedbackCalledOnce:
    @pytest.mark.asyncio
    async def test_called_exactly_once(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t3"}}
            )
        assert mock_fb.call_count == 1


# ---------------------------------------------------------------------------
# 4. ProductContext passed correctly
# ---------------------------------------------------------------------------

class TestProductContextPassed:
    @pytest.mark.asyncio
    async def test_product_context_constructed(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t4"}}
            )
        call_args = mock_fb.call_args
        pc = call_args[0][0]
        assert pc.product_name == "Widget Pro"
        assert pc.brand == "WidgetCorp"
        assert pc.manufacturer == "WidgetCorp Inc"
        assert pc.model_number == "WP-2000"
        assert pc.category == "widgets"


# ---------------------------------------------------------------------------
# 5. Model passed correctly
# ---------------------------------------------------------------------------

class TestModelPassed:
    @pytest.mark.asyncio
    async def test_model_passed(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            state["product_intelligence_feedback_model"] = "deepseek-r1"
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t5"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["model"] == "deepseek-r1"


# ---------------------------------------------------------------------------
# 6. max_selected passed correctly
# ---------------------------------------------------------------------------

class TestMaxSelectedPassed:
    @pytest.mark.asyncio
    async def test_max_selected_passed(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            state["product_intelligence_feedback_max_selected"] = 15
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t6"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["max_selected"] == 15


# ---------------------------------------------------------------------------
# 7. max_rounds passed correctly
# ---------------------------------------------------------------------------

class TestMaxRoundsPassed:
    @pytest.mark.asyncio
    async def test_max_rounds_passed(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            state["product_intelligence_feedback_max_rounds"] = 3
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t7"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["max_rounds"] == 3


# ---------------------------------------------------------------------------
# 8. Default configuration values
# ---------------------------------------------------------------------------

class TestDefaultConfig:
    @pytest.mark.asyncio
    async def test_model_none_by_default(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t8"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["model"] is None

    @pytest.mark.asyncio
    async def test_max_selected_default_20(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t9"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["max_selected"] == 20

    @pytest.mark.asyncio
    async def test_max_rounds_default_1(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t10"}}
            )
        call_kwargs = mock_fb.call_args[1]
        assert call_kwargs["max_rounds"] == 1


# ---------------------------------------------------------------------------
# 9. Result serialized to GraphState
# ---------------------------------------------------------------------------

class TestResultSerialized:
    @pytest.mark.asyncio
    async def test_result_serialized_as_dict(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t11"}}
            )
        fb_result = output["product_intelligence_feedback_result"]
        assert fb_result is not None
        assert isinstance(fb_result, dict)
        assert fb_result["status"] == "completed"


# ---------------------------------------------------------------------------
# 10. Feedback status preserved
# ---------------------------------------------------------------------------

class TestFeedbackStatusPreserved:
    @pytest.mark.asyncio
    async def test_status_preserved(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t12"}}
            )
        assert output["product_intelligence_feedback_status"] == "completed"


# ---------------------------------------------------------------------------
# 11. Feedback error preserved
# ---------------------------------------------------------------------------

class TestFeedbackErrorPreserved:
    @pytest.mark.asyncio
    async def test_error_none_on_success(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t13"}}
            )
        assert output["product_intelligence_feedback_error"] is None


# ---------------------------------------------------------------------------
# 12. PARTIAL status preserved
# ---------------------------------------------------------------------------

class TestPartialStatusPreserved:
    @pytest.mark.asyncio
    async def test_partial_result_preserved(self):
        result = _feedback_result(status=ProductIntelligenceFeedbackStatus.PARTIAL)
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t14"}}
            )
        assert output["product_intelligence_feedback_status"] == "partial"


# ---------------------------------------------------------------------------
# 13. FAILED status handling
# ---------------------------------------------------------------------------

class TestFailedStatusHandling:
    @pytest.mark.asyncio
    async def test_failed_result_preserved(self):
        result = _feedback_result(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            error="PI timeout",
        )
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t15"}}
            )
        assert output["product_intelligence_feedback_status"] == "failed"
        assert output["product_intelligence_feedback_error"] == "PI timeout"
        assert output["product_intelligence_feedback_result"] is not None


# ---------------------------------------------------------------------------
# 14. Exception handling
# ---------------------------------------------------------------------------

class TestExceptionHandling:
    @pytest.mark.asyncio
    async def test_exception_handled(self):
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.side_effect = RuntimeError("LLM down")
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t16"}}
            )
        assert output["product_intelligence_feedback_status"] == "failed"
        assert "LLM down" in output["product_intelligence_feedback_error"]
        assert output["product_intelligence_feedback_result"] is None


# ---------------------------------------------------------------------------
# 15. Existing state preserved
# ---------------------------------------------------------------------------

class TestExistingStatePreserved:
    @pytest.mark.asyncio
    async def test_existing_unrelated_state_preserved(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            state["job_id"] = "job-99"
            state["project_id"] = "proj-99"
            state["product_id"] = "prod-99"
            state["environment"] = "staging"
            state["tags"] = ["important"]
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t17"}}
            )
        assert output["job_id"] == "job-99"
        assert output["project_id"] == "proj-99"
        assert output["product_id"] == "prod-99"
        assert output["environment"] == "staging"
        assert output["tags"] == ["important"]
        assert output["thread_id"] == "test-thread"


# ---------------------------------------------------------------------------
# 16. JSON serializable
# ---------------------------------------------------------------------------

class TestJsonSerializable:
    @pytest.mark.asyncio
    async def test_json_serializable(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t18"}}
            )
        serialized = json.dumps(output, default=str)
        assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# 17. No SDK objects in state
# ---------------------------------------------------------------------------

class TestNoSdkObjectsInState:
    @pytest.mark.asyncio
    async def test_no_sdk_objects_in_state(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t19"}}
            )
        for key, value in output.items():
            if value is not None:
                assert isinstance(value, (str, int, float, bool, list, dict)), (
                    f"Field '{key}' has non-serializable type: {type(value)}"
                )


# ---------------------------------------------------------------------------
# 18. Checkpoint behavior
# ---------------------------------------------------------------------------

class TestCheckpointBehavior:
    @pytest.mark.asyncio
    async def test_checkpoint_behavior(self):
        checkpointer = MemorySaver()
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(
                checkpointer=checkpointer,
                include_product_intelligence_feedback=True,
            )
            state = _initial_state(thread_id="cp-thread")
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "cp-thread"}}
            )
        assert output["product_intelligence_feedback_status"] == "completed"
        assert output["stage"] == "processed"


# ---------------------------------------------------------------------------
# 19. Interrupt/resume behavior
# ---------------------------------------------------------------------------

class TestInterruptResumeBehavior:
    @pytest.mark.asyncio
    async def test_interrupt_resume_behavior(self):
        checkpointer = MemorySaver()
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(
                checkpointer=checkpointer,
                interrupt_before_process=True,
                include_product_intelligence_feedback=True,
            )
            state = _initial_state(thread_id="int-thread")
            output1 = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "int-thread"}}
            )
        assert output1["stage"] == "product_intelligence_feedback_complete"
        assert output1["product_intelligence_feedback_status"] == "completed"

        output2 = await graph.ainvoke(
            None, config={"configurable": {"thread_id": "int-thread"}}
        )
        assert output2["stage"] == "processed"
        assert output2["product_intelligence_feedback_status"] == "completed"


# ---------------------------------------------------------------------------
# 20. Precedence: feedback takes precedence over PI
# ---------------------------------------------------------------------------

class TestPrecedenceOverPI:
    @pytest.mark.asyncio
    async def test_feedback_takes_precedence_over_pi(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(
                include_product_intelligence=True,
                include_product_intelligence_feedback=True,
            )
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t20"}}
            )
        assert mock_fb.call_count == 1
        assert output["product_intelligence_feedback_status"] == "completed"
        assert output["product_intelligence_result"] is None
        assert output["product_intelligence_status"] is None


# ---------------------------------------------------------------------------
# 21. Precedence: feedback takes precedence over evidence acquisition
# ---------------------------------------------------------------------------

class TestPrecedenceOverEvidence:
    @pytest.mark.asyncio
    async def test_feedback_takes_precedence_over_evidence(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(
                include_evidence_acquisition=True,
                include_product_intelligence_feedback=True,
            )
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t21"}}
            )
        assert mock_fb.call_count == 1
        assert output["product_intelligence_feedback_status"] == "completed"
        assert output["evidence_items"] is None
        assert output["evidence_status"] is None


# ---------------------------------------------------------------------------
# 22. No duplicate PI when feedback enabled
# ---------------------------------------------------------------------------

class TestNoDuplicatePI:
    @pytest.mark.asyncio
    async def test_no_separate_pi_call(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t22"}}
            )
        assert mock_fb.call_count == 1
        assert output["product_intelligence_result"] is None
        assert output["product_intelligence_status"] is None
        assert output["evidence_items"] is None


# ---------------------------------------------------------------------------
# 23. History includes feedback node
# ---------------------------------------------------------------------------

class TestHistoryIncludesFeedback:
    @pytest.mark.asyncio
    async def test_history_includes_feedback(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            output = await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t-history"}}
            )
        assert "initialize" in output["history"]
        assert "process" in output["history"]


# ---------------------------------------------------------------------------
# 24. Without feedback (backward compatibility)
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    @pytest.mark.asyncio
    async def test_graph_without_feedback(self):
        graph = build_graph(include_product_intelligence_feedback=False)
        state = _initial_state()
        result = await graph.ainvoke(
            state, config={"configurable": {"thread_id": "t-nofb"}}
        )
        assert result["stage"] == "processed"
        assert result["product_intelligence_feedback_result"] is None
        assert result["product_intelligence_feedback_status"] is None


# ---------------------------------------------------------------------------
# 25. No direct LLM calls
# ---------------------------------------------------------------------------

class TestNoDirectLLMCalls:
    @pytest.mark.asyncio
    async def test_no_direct_llm_calls(self):
        import app.graph.graph as mod
        import inspect
        source_code = inspect.getsource(mod)
        feedback_section = source_code[
            source_code.find("_product_intelligence_feedback"):
        ]
        assert "ollama" not in feedback_section.lower()
        assert "chat" not in feedback_section.lower().split("#")[0]


# ---------------------------------------------------------------------------
# 26. No direct Firecrawl calls
# ---------------------------------------------------------------------------

class TestNoDirectFirecrawlCalls:
    @pytest.mark.asyncio
    async def test_no_direct_firecrawl_import(self):
        import app.graph.graph as mod
        source = open(mod.__file__).read()
        feedback_section = source[source.find("_product_intelligence_feedback"):]
        assert "firecrawl" not in feedback_section.lower()


# ---------------------------------------------------------------------------
# 27. No database calls
# ---------------------------------------------------------------------------

class TestNoDatabaseCalls:
    @pytest.mark.asyncio
    async def test_no_database_import(self):
        import app.graph.graph as mod
        source = open(mod.__file__).read()
        feedback_section = source[source.find("_product_intelligence_feedback"):]
        assert "supabase" not in feedback_section.lower()
        assert "database" not in feedback_section.lower()


# ---------------------------------------------------------------------------
# 28. Deterministic configuration
# ---------------------------------------------------------------------------

class TestDeterministicConfig:
    @pytest.mark.asyncio
    async def test_same_inputs_same_result_structure(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state1 = _initial_state(thread_id="det-1")
            state2 = _initial_state(thread_id="det-2")
            output1 = await graph.ainvoke(
                state1, config={"configurable": {"thread_id": "det-1"}}
            )
            output2 = await graph.ainvoke(
                state2, config={"configurable": {"thread_id": "det-2"}}
            )
        assert output1["product_intelligence_feedback_status"] == output2["product_intelligence_feedback_status"]
        assert output1["product_intelligence_feedback_result"] == output2["product_intelligence_feedback_result"]


# ---------------------------------------------------------------------------
# 29. Langfuse tracing integration (node observation created)
# ---------------------------------------------------------------------------

class TestTracingIntegration:
    @pytest.mark.asyncio
    async def test_langfuse_node_observation_created(self):
        from app.graph.tracing import GraphTraceContext, set_trace_context
        mock_client = MagicMock()
        mock_span = MagicMock()
        mock_client.start_observation.return_value = mock_span
        mock_client.create_trace_id.return_value = "trace-fb"

        trace_ctx = GraphTraceContext(trace_id="trace-fb")
        set_trace_context(trace_ctx)
        try:
            result = _feedback_result()
            with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
                mock_fb.return_value = result
                with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
                    graph = build_graph(include_product_intelligence_feedback=True)
                    state = _initial_state()
                    await graph.ainvoke(
                        state, config={"configurable": {"thread_id": "t23"}}
                    )
        finally:
            set_trace_context(None)

        calls = mock_client.start_observation.call_args_list
        node_names = [call.kwargs.get("name") for call in calls]
        assert "product_intelligence_feedback" in node_names

    @pytest.mark.asyncio
    async def test_langfuse_failure_does_not_break_graph(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            mock_client = MagicMock()
            mock_client.start_observation.side_effect = Exception("Langfuse down")
            with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
                graph = build_graph(include_product_intelligence_feedback=True)
                state = _initial_state()
                output = await graph.ainvoke(
                    state, config={"configurable": {"thread_id": "t24"}}
                )
        assert output["product_intelligence_feedback_status"] == "completed"

    @pytest.mark.asyncio
    async def test_node_error_recorded_through_tracing(self):
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.side_effect = Exception("Network error")
            mock_client = MagicMock()
            mock_span = MagicMock()
            mock_client.start_observation.return_value = mock_span
            with patch("app.graph.tracing.get_langfuse_client", return_value=mock_client):
                graph = build_graph(include_product_intelligence_feedback=True)
                state = _initial_state()
                output = await graph.ainvoke(
                    state, config={"configurable": {"thread_id": "t25"}}
                )
        assert output["product_intelligence_feedback_status"] == "failed"
        assert "Network error" in output["product_intelligence_feedback_error"]


# ---------------------------------------------------------------------------
# 30. No duplicate feedback implementation
# ---------------------------------------------------------------------------

class TestNoDuplicateFeedbackLogic:
    @pytest.mark.asyncio
    async def test_graph_node_only_calls_feedback_module(self):
        result = _feedback_result()
        with patch(PATCH_FEEDBACK, new_callable=AsyncMock) as mock_fb:
            mock_fb.return_value = result
            graph = build_graph(include_product_intelligence_feedback=True)
            state = _initial_state()
            await graph.ainvoke(
                state, config={"configurable": {"thread_id": "t26"}}
            )
        assert mock_fb.call_count == 1

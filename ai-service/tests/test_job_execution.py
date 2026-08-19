"""Focused tests for execute_ai_job() (Step 9F).

These tests verify the job execution service that orchestrates graph-based
product intelligence execution.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
The graph and input preparation layers are mocked where appropriate.
"""
import json
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.source_discovery.models import ProductContext
from app.services.jobs.execution import (
    ExecutionStatus,
    JobExecutionResult,
    execute_ai_job,
)

# ---------------------------------------------------------------------------
# Patch targets
# ---------------------------------------------------------------------------

PATCH_CREATE_STATE = "app.services.jobs.execution.create_product_graph_state"
PATCH_BUILD_GRAPH = "app.services.jobs.execution.build_graph"
PATCH_INVOKE = "app.services.jobs.execution.invoke_with_tracing"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product() -> ProductContext:
    return ProductContext(product_name="Widget A")


def _completed_state(**overrides) -> Dict[str, Any]:
    base = {
        "thread_id": "t1",
        "stage": "processed",
        "message": "Graph processing complete",
        "counter": 2,
        "history": ["initialize", "process"],
        "job_id": None,
        "project_id": None,
        "product_id": None,
        "environment": None,
        "tags": None,
        "selected_sources": None,
        "evidence_items": None,
        "evidence_status": None,
        "evidence_error": None,
        "total_sources": None,
        "successful_sources": None,
        "failed_sources": None,
        "product_context": {"product_name": "Widget A"},
        "product_intelligence_result": {"status": "completed"},
        "product_intelligence_status": "completed",
        "product_intelligence_error": None,
        "product_intelligence_model": None,
        "product_intelligence_max_selected": None,
        "product_intelligence_feedback_result": None,
        "product_intelligence_feedback_status": None,
        "product_intelligence_feedback_error": None,
        "product_intelligence_feedback_model": None,
        "product_intelligence_feedback_max_selected": None,
        "product_intelligence_feedback_max_rounds": None,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# 1. Valid job executes graph
# ---------------------------------------------------------------------------

class TestValidJobExecutes:
    @pytest.mark.asyncio
    async def test_returns_job_execution_result(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert isinstance(result, JobExecutionResult)

    @pytest.mark.asyncio
    async def test_completed_status_on_success(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.status == ExecutionStatus.COMPLETED


# ---------------------------------------------------------------------------
# 2. create_product_graph_state called correctly
# ---------------------------------------------------------------------------

class TestCreateStateCalled:
    @pytest.mark.asyncio
    async def test_called_once(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            mock_cs.assert_called_once()

    @pytest.mark.asyncio
    async def test_receives_product_context(self):
        product = _product()
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(product, thread_id="t1")
            call_args = mock_cs.call_args
            assert call_args[0][0] is product

    @pytest.mark.asyncio
    async def test_receives_thread_id(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="my-thread")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["thread_id"] == "my-thread"


# ---------------------------------------------------------------------------
# 3. build_graph called correctly
# ---------------------------------------------------------------------------

class TestBuildGraphCalled:
    @pytest.mark.asyncio
    async def test_called_once(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            mock_bg.assert_called_once()

    @pytest.mark.asyncio
    async def test_include_product_intelligence_true(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1", include_product_intelligence=True)
            call_kwargs = mock_bg.call_args[1]
            assert call_kwargs["include_product_intelligence"] is True

    @pytest.mark.asyncio
    async def test_include_product_intelligence_false(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1", include_product_intelligence=False)
            call_kwargs = mock_bg.call_args[1]
            assert call_kwargs["include_product_intelligence"] is False

    @pytest.mark.asyncio
    async def test_checkpointer_passed(self):
        cp = MagicMock()
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1", checkpointer=cp)
            call_kwargs = mock_bg.call_args[1]
            assert call_kwargs["checkpointer"] is cp


# ---------------------------------------------------------------------------
# 4. graph.ainvoke called exactly once (via invoke_with_tracing)
# ---------------------------------------------------------------------------

class TestGraphInvocation:
    @pytest.mark.asyncio
    async def test_invoke_called_once(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            mock_inv.assert_called_once()

    @pytest.mark.asyncio
    async def test_invoke_receives_compiled_graph(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            call_args = mock_inv.call_args
            assert call_args[0][0] is mock_bg.return_value


# ---------------------------------------------------------------------------
# 5–8. Identifier propagation
# ---------------------------------------------------------------------------

class TestIdentifierPropagation:
    @pytest.mark.asyncio
    async def test_thread_id_to_invoke(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state(thread_id="my-thread")) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state(thread_id="my-thread")
            result = await execute_ai_job(_product(), thread_id="my-thread")
            assert result.thread_id == "my-thread"
            call_args = mock_inv.call_args
            assert call_args[0][2] == "my-thread"

    @pytest.mark.asyncio
    async def test_job_id_propagated(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1", job_id="j-99")
            assert result.job_id == "j-99"
            call_kwargs = mock_inv.call_args[1]
            assert call_kwargs["job_id"] == "j-99"

    @pytest.mark.asyncio
    async def test_project_id_propagated(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1", project_id="p-1")
            assert result.project_id == "p-1"
            call_kwargs = mock_inv.call_args[1]
            assert call_kwargs["project_id"] == "p-1"

    @pytest.mark.asyncio
    async def test_product_id_propagated(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1", product_id="prod-1")
            assert result.product_id == "prod-1"
            call_kwargs = mock_inv.call_args[1]
            assert call_kwargs["product_id"] == "prod-1"


# ---------------------------------------------------------------------------
# 9. ProductContext preserved
# ---------------------------------------------------------------------------

class TestProductContextPreserved:
    @pytest.mark.asyncio
    async def test_product_context_passed_to_create_state(self):
        product = ProductContext(
            product_name="Test",
            brand="Acme",
            model_number="X-100",
        )
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(product, thread_id="t1")
            assert mock_cs.call_args[0][0] is product


# ---------------------------------------------------------------------------
# 10–12. Model, max_selected, include_product_intelligence propagation
# ---------------------------------------------------------------------------

class TestParameterPropagation:
    @pytest.mark.asyncio
    async def test_model_to_create_state(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1", model="deepseek-r1")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_model"] == "deepseek-r1"

    @pytest.mark.asyncio
    async def test_max_selected_to_create_state(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1", max_selected=10)
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_max_selected"] == 10

    @pytest.mark.asyncio
    async def test_model_none_by_default(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_model"] is None

    @pytest.mark.asyncio
    async def test_max_selected_default_20(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_max_selected"] == 20


# ---------------------------------------------------------------------------
# 13–14. Successful result and final state
# ---------------------------------------------------------------------------

class TestSuccessfulResult:
    @pytest.mark.asyncio
    async def test_final_state_preserved(self):
        state = _completed_state()
        with patch(PATCH_CREATE_STATE, return_value=state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.final_state == state

    @pytest.mark.asyncio
    async def test_final_state_is_dict(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert isinstance(result.final_state, dict)


# ---------------------------------------------------------------------------
# 15. Final state JSON serializable
# ---------------------------------------------------------------------------

class TestFinalStateSerialization:
    @pytest.mark.asyncio
    async def test_json_dumps_succeeds(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            serialized = json.dumps(result.final_state)
            assert isinstance(serialized, str)

    @pytest.mark.asyncio
    async def test_json_round_trip(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            deserialized = json.loads(json.dumps(result.final_state))
            assert deserialized["product_context"]["product_name"] == "Widget A"


# ---------------------------------------------------------------------------
# 16–17. Graph failure returns FAILED, error preserved
# ---------------------------------------------------------------------------

class TestGraphFailure:
    @pytest.mark.asyncio
    async def test_invoke_exception_returns_failed(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.side_effect = RuntimeError("Graph crashed")
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.status == ExecutionStatus.FAILED

    @pytest.mark.asyncio
    async def test_error_message_preserved(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.side_effect = RuntimeError("Graph crashed")
            result = await execute_ai_job(_product(), thread_id="t1")
            assert "Graph crashed" in result.error

    @pytest.mark.asyncio
    async def test_final_state_none_on_failure(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.side_effect = RuntimeError("Graph crashed")
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.final_state is None

    @pytest.mark.asyncio
    async def test_identifiers_preserved_on_failure(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.side_effect = RuntimeError("Graph crashed")
            result = await execute_ai_job(
                _product(), thread_id="t1", job_id="j-1",
                project_id="p-1", product_id="prod-1",
            )
            assert result.thread_id == "t1"
            assert result.job_id == "j-1"
            assert result.project_id == "p-1"
            assert result.product_id == "prod-1"


# ---------------------------------------------------------------------------
# 18. Interrupted execution
# ---------------------------------------------------------------------------

class TestInterruptedExecution:
    @pytest.mark.asyncio
    async def test_interrupted_stage_returns_interrupted(self):
        state = _completed_state(stage="interrupted")
        with patch(PATCH_CREATE_STATE, return_value=state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.status == ExecutionStatus.INTERRUPTED

    @pytest.mark.asyncio
    async def test_pi_failed_returns_failed(self):
        state = _completed_state(
            stage="product_intelligence_failed",
            product_intelligence_status="failed",
            product_intelligence_error="LLM timeout",
        )
        with patch(PATCH_CREATE_STATE, return_value=state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.status == ExecutionStatus.FAILED
            assert "LLM timeout" in result.error


# ---------------------------------------------------------------------------
# 19. Thread/checkpoint configuration
# ---------------------------------------------------------------------------

class TestCheckpointConfig:
    @pytest.mark.asyncio
    async def test_thread_id_in_create_state_kwargs(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t-checkpoint")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["thread_id"] == "t-checkpoint"


# ---------------------------------------------------------------------------
# 20–23. No direct calls to PI / Firecrawl / LLM / database
# ---------------------------------------------------------------------------

class TestNoDirectCalls:
    @pytest.mark.asyncio
    async def test_no_direct_pi_call(self):
        import app.services.jobs.execution as mod
        source = open(mod.__file__).read()
        # Should not import run_product_intelligence directly
        assert "run_product_intelligence" not in source

    @pytest.mark.asyncio
    async def test_no_direct_firecrawl_import(self):
        import app.services.jobs.execution as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "firecrawl" not in imp.lower()

    @pytest.mark.asyncio
    async def test_no_direct_llm_import(self):
        import app.services.jobs.execution as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "ollama" not in imp.lower()

    @pytest.mark.asyncio
    async def test_no_database_import(self):
        import app.services.jobs.execution as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "supabase" not in imp.lower()
            assert "database" not in imp.lower()


# ---------------------------------------------------------------------------
# 24. No new retry logic
# ---------------------------------------------------------------------------

class TestNoRetry:
    @pytest.mark.asyncio
    async def test_no_retry_import(self):
        import app.services.jobs.execution as mod
        source = open(mod.__file__).read()
        assert "tenacity" not in source.lower()
        assert "retry" not in source.lower().split("#")[0]


# ---------------------------------------------------------------------------
# 25. Deterministic execution configuration
# ---------------------------------------------------------------------------

class TestDeterministicConfig:
    @pytest.mark.asyncio
    async def test_same_inputs_same_result_structure(self):
        product = _product()
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            r1 = await execute_ai_job(product, thread_id="t1")
            r2 = await execute_ai_job(product, thread_id="t1")
            assert r1.status == r2.status
            assert r1.thread_id == r2.thread_id
            assert r1.final_state == r2.final_state


# ---------------------------------------------------------------------------
# 26. No fabricated data
# ---------------------------------------------------------------------------

class TestNoFabrication:
    @pytest.mark.asyncio
    async def test_error_none_when_success(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.error is None

    @pytest.mark.asyncio
    async def test_final_state_from_graph_not_fabricated(self):
        custom_state = _completed_state(stage="product_intelligence_complete")
        with patch(PATCH_CREATE_STATE, return_value=custom_state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = custom_state
            result = await execute_ai_job(_product(), thread_id="t1")
            assert result.final_state["stage"] == "product_intelligence_complete"


# ---------------------------------------------------------------------------
# 27. No SDK/runtime objects in result
# ---------------------------------------------------------------------------

class TestNoSdkInResult:
    @pytest.mark.asyncio
    async def test_result_is_pydantic_model(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert hasattr(result, "model_dump")

    @pytest.mark.asyncio
    async def test_result_json_serializable(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            serialized = json.dumps(result.model_dump())
            assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# 28. Existing graph integration remains compatible
# ---------------------------------------------------------------------------

class TestGraphCompatibility:
    @pytest.mark.asyncio
    async def test_build_graph_receives_correct_kwargs(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence=False,
            )
            call_kwargs = mock_bg.call_args[1]
            assert "checkpointer" in call_kwargs
            assert "include_product_intelligence" in call_kwargs
            assert "include_product_intelligence_feedback" in call_kwargs

    @pytest.mark.asyncio
    async def test_invoke_with_tracing_receives_identifiers(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                job_id="j-1", project_id="p-1",
                product_id="prod-1", environment="staging",
                tags=["test"],
            )
            call_kwargs = mock_inv.call_args[1]
            assert call_kwargs["job_id"] == "j-1"
            assert call_kwargs["project_id"] == "p-1"
            assert call_kwargs["product_id"] == "prod-1"
            assert call_kwargs["environment"] == "staging"
            assert call_kwargs["tags"] == ["test"]


# ---------------------------------------------------------------------------
# 29–34. Feedback parameter propagation
# ---------------------------------------------------------------------------

class TestFeedbackParameterPropagation:
    @pytest.mark.asyncio
    async def test_feedback_disabled_by_default(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            call_kwargs = mock_bg.call_args[1]
            assert call_kwargs["include_product_intelligence_feedback"] is False

    @pytest.mark.asyncio
    async def test_feedback_flag_passed_to_build_graph(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence_feedback=True,
            )
            call_kwargs = mock_bg.call_args[1]
            assert call_kwargs["include_product_intelligence_feedback"] is True

    @pytest.mark.asyncio
    async def test_feedback_model_to_create_state(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                feedback_model="deepseek-r1",
            )
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_feedback_model"] == "deepseek-r1"

    @pytest.mark.asyncio
    async def test_feedback_max_selected_to_create_state(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                feedback_max_selected=10,
            )
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_feedback_max_selected"] == 10

    @pytest.mark.asyncio
    async def test_feedback_max_rounds_to_create_state(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                feedback_max_rounds=3,
            )
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_feedback_max_rounds"] == 3

    @pytest.mark.asyncio
    async def test_feedback_params_none_by_default(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(_product(), thread_id="t1")
            call_kwargs = mock_cs.call_args[1]
            assert call_kwargs["product_intelligence_feedback_model"] is None
            assert call_kwargs["product_intelligence_feedback_max_selected"] is None
            assert call_kwargs["product_intelligence_feedback_max_rounds"] is None


# ---------------------------------------------------------------------------
# 35. Execution still goes through invoke_with_tracing
# ---------------------------------------------------------------------------

class TestExecutionThroughInvokeWithTracing:
    @pytest.mark.asyncio
    async def test_invoke_called_with_feedback_enabled(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence_feedback=True,
            )
            mock_inv.assert_called_once()


# ---------------------------------------------------------------------------
# 36. Identifiers preserved with feedback
# ---------------------------------------------------------------------------

class TestIdentifiersWithFeedback:
    @pytest.mark.asyncio
    async def test_identifiers_propagated_with_feedback(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(
                _product(), thread_id="t1",
                job_id="j-1", project_id="p-1",
                product_id="prod-1",
                include_product_intelligence_feedback=True,
            )
            assert result.thread_id == "t1"
            assert result.job_id == "j-1"
            assert result.project_id == "p-1"
            assert result.product_id == "prod-1"


# ---------------------------------------------------------------------------
# 37. final_state JSON serializable with feedback
# ---------------------------------------------------------------------------

class TestFinalStateSerializationWithFeedback:
    @pytest.mark.asyncio
    async def test_json_dumps_succeeds(self):
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence_feedback=True,
            )
            serialized = json.dumps(result.final_state)
            assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# 38. Feedback FAILED status returns FAILED in job result
# ---------------------------------------------------------------------------

class TestFeedbackStatusInJobResult:
    @pytest.mark.asyncio
    async def test_feedback_failed_returns_failed(self):
        state = _completed_state(
            stage="product_intelligence_feedback_failed",
            product_intelligence_feedback_status="failed",
            product_intelligence_feedback_error="PI timeout",
        )
        with patch(PATCH_CREATE_STATE, return_value=state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence_feedback=True,
            )
            assert result.status == ExecutionStatus.FAILED
            assert "PI timeout" in result.error

    @pytest.mark.asyncio
    async def test_feedback_completed_returns_completed(self):
        state = _completed_state(
            stage="product_intelligence_feedback_complete",
            product_intelligence_feedback_status="completed",
        )
        with patch(PATCH_CREATE_STATE, return_value=state) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(
                _product(), thread_id="t1",
                include_product_intelligence_feedback=True,
            )
            assert result.status == ExecutionStatus.COMPLETED


# ---------------------------------------------------------------------------
# 39. No direct feedback function call from job service
# ---------------------------------------------------------------------------

class TestNoDirectFeedbackCall:
    @pytest.mark.asyncio
    async def test_no_direct_feedback_import(self):
        import app.services.jobs.execution as mod
        source = open(mod.__file__).read()
        assert "run_product_intelligence_feedback" not in source

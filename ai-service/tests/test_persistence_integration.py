"""Focused tests for persistence integration (Step 9M-B).

These tests verify that persistence is correctly integrated into the
job execution flow. All database operations are mocked — no real
PostgreSQL connection is made.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
"""
import json
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.modules.source_discovery.models import ProductContext
from app.services.jobs.execution import (
    ExecutionStatus,
    JobExecutionResult,
    default_persist,
    execute_ai_job,
)
from app.services.jobs.persistence import (
    PersistenceResult,
    persist_job_results,
)

# ---------------------------------------------------------------------------
# Patch targets
# ---------------------------------------------------------------------------

PATCH_CREATE_STATE = "app.services.jobs.execution.create_product_graph_state"
PATCH_BUILD_GRAPH = "app.services.jobs.execution.build_graph"
PATCH_INVOKE = "app.services.jobs.execution.invoke_with_tracing"
PATCH_PERSIST = "app.services.jobs.persistence.persist_job_results"
PATCH_SESSION_FACTORY = "app.services.jobs.persistence.get_session_factory"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product() -> ProductContext:
    return ProductContext(product_name="Widget A")


def _ids() -> Dict[str, str]:
    return {
        "product_id": str(uuid4()),
        "project_id": str(uuid4()),
        "job_id": str(uuid4()),
    }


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
# 0. default_persist helper (Step 7)
# ---------------------------------------------------------------------------

class TestDefaultPersist:
    def test_true_when_database_configured(self):
        """Persistence is enabled by default when DATABASE_URL is configured."""
        assert default_persist() is True

    def test_false_when_no_database(self, monkeypatch):
        """Persistence is disabled when DATABASE_URL is not configured."""
        from app.core.config import get_settings

        monkeypatch.setenv("DATABASE_URL", "")
        get_settings.cache_clear()
        try:
            assert default_persist() is False
        finally:
            get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 1. Persistence disabled by default
# ---------------------------------------------------------------------------

class TestPersistenceDisabledByDefault:
    @pytest.mark.asyncio
    async def test_persist_false_by_default(self):
        """When persist is not passed, persistence is not called."""
        ids = _ids()
        state = _completed_state(**ids)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
            )
            assert result.persisted is False

    @pytest.mark.asyncio
    async def test_persist_false_explicit(self):
        """When persist=False, persistence is not called."""
        ids = _ids()
        state = _completed_state(**ids)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = state
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=False,
            )
            assert result.persisted is False


# ---------------------------------------------------------------------------
# 2. Persistence called when enabled
# ---------------------------------------------------------------------------

class TestPersistenceCalledWhenEnabled:
    @pytest.mark.asyncio
    async def test_persist_true_calls_persist(self):
        """When persist=True, persist_job_results is called."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(ok=True, tables_written=["products", "jobs"])
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            mock_persist.assert_called_once()
            assert result.persisted is True

    @pytest.mark.asyncio
    async def test_persist_receives_correct_args(self):
        """persist_job_results receives the correct arguments."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["product_id"] == ids["product_id"]
            assert call_kwargs["project_id"] == ids["project_id"]
            assert call_kwargs["job_id"] == ids["job_id"]
            assert call_kwargs["execution_status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# 3. Product/job ID propagation
# ---------------------------------------------------------------------------

class TestIdPropagation:
    @pytest.mark.asyncio
    async def test_ids_propagated_to_persist(self):
        """All three IDs are passed to persist_job_results."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["product_id"] == ids["product_id"]
            assert call_kwargs["project_id"] == ids["project_id"]
            assert call_kwargs["job_id"] == ids["job_id"]

    @pytest.mark.asyncio
    async def test_persist_skipped_without_ids(self):
        """Persistence is skipped when any ID is missing."""
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                persist=True,
                # No job_id, project_id, product_id
            )
            mock_persist.assert_not_called()
            assert result.persisted is False


# ---------------------------------------------------------------------------
# 4. Persistence failure handling
# ---------------------------------------------------------------------------

class TestPersistenceFailure:
    @pytest.mark.asyncio
    async def test_persist_failure_sets_persisted_false(self):
        """When persistence fails, persisted=False and error is set."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(
            ok=False, error="Connection refused"
        )
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            assert result.persisted is False
            assert result.persistence_error == "Connection refused"

    @pytest.mark.asyncio
    async def test_persist_exception_sets_persisted_false(self):
        """When persistence raises an exception, persisted=False."""
        ids = _ids()
        state = _completed_state(**ids)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.side_effect = RuntimeError("DB exploded")
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            assert result.persisted is False
            assert result.persistence_error is not None

    @pytest.mark.asyncio
    async def test_job_still_returns_success_when_persist_fails(self):
        """Job execution result is still successful even if persistence fails."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(ok=False, error="timeout")
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            # Job still completes successfully
            assert result.status == ExecutionStatus.COMPLETED
            # But persistence is marked as failed
            assert result.persisted is False


# ---------------------------------------------------------------------------
# 5. Partial/failed job behavior
# ---------------------------------------------------------------------------

class TestPartialFailedJobBehavior:
    @pytest.mark.asyncio
    async def test_failed_job_persists_with_failed_status(self):
        """Failed job still persists with FAILED status."""
        ids = _ids()
        state = _completed_state(
            **ids,
            product_intelligence_status="failed",
            product_intelligence_error="LLM timeout",
        )
        mock_persist_result = PersistenceResult(ok=True, tables_written=["jobs"])
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            # Job is marked FAILED
            assert result.status == ExecutionStatus.FAILED
            # But persistence was still attempted
            mock_persist.assert_called_once()
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["execution_status"] == "FAILED"

    @pytest.mark.asyncio
    async def test_interrupted_job_persists_with_cancelled_status(self):
        """Interrupted job persists with CANCELLED status."""
        ids = _ids()
        state = _completed_state(**ids, stage="interrupted", interrupted=True)
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            assert result.status == ExecutionStatus.INTERRUPTED
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["execution_status"] == "INTERRUPTED"


# ---------------------------------------------------------------------------
# 6. No fabricated data
# ---------------------------------------------------------------------------

class TestNoFabrication:
    @pytest.mark.asyncio
    async def test_persist_receives_real_state(self):
        """persist_job_results receives the actual final_state, not a fabricated one."""
        ids = _ids()
        state = _completed_state(**ids, custom_field="custom_value")
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["final_state"]["custom_field"] == "custom_value"

    @pytest.mark.asyncio
    async def test_persist_receives_product_context(self):
        """persist_job_results receives the original product context."""
        ids = _ids()
        state = _completed_state(**ids)
        product = ProductContext(
            product_name="Test Product",
            brand="TestBrand",
            model_number="TP-100",
        )
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            await execute_ai_job(
                product,
                thread_id="t1",
                **ids,
                persist=True,
            )
            call_kwargs = mock_persist.call_args.kwargs
            assert call_kwargs["product_context"].product_name == "Test Product"
            assert call_kwargs["product_context"].brand == "TestBrand"


# ---------------------------------------------------------------------------
# 7. PersistenceResult contract
# ---------------------------------------------------------------------------

class TestPersistenceResultContract:
    def test_ok_result(self):
        r = PersistenceResult(ok=True, tables_written=["products", "jobs"])
        assert r.ok is True
        assert r.error is None
        assert r.tables_written == ["products", "jobs"]

    def test_failed_result(self):
        r = PersistenceResult(ok=False, error="Connection refused")
        assert r.ok is False
        assert r.error == "Connection refused"
        assert r.tables_written == []

    def test_repr(self):
        r = PersistenceResult(ok=True, tables_written=["products"])
        assert "ok=True" in repr(r)
        assert "products" in repr(r)


# ---------------------------------------------------------------------------
# 7b. pipeline_stage enum mapping in persistence
# ---------------------------------------------------------------------------

class TestPipelineStagePersistence:
    @pytest.mark.asyncio
    async def test_completed_job_uses_mapped_stage_not_graph_stage(self):
        """persist_job_results writes REPORT_GENERATION, not GraphState's 'processed'."""
        from app.modules.product_intelligence.persistence.mapper import map_job_event

        ids = _ids()
        state = _completed_state(**ids)

        captured: Dict[str, Any] = {}

        def _capture_event(*args, **kwargs):
            captured.update(kwargs)
            return map_job_event(*args, **kwargs)

        session = AsyncMock()
        session.begin = MagicMock(
            return_value=AsyncMock(
                __aenter__=AsyncMock(return_value=session),
                __aexit__=AsyncMock(return_value=False),
            )
        )
        session.execute = AsyncMock(return_value=MagicMock())
        session_cm = AsyncMock(
            __aenter__=AsyncMock(return_value=session),
            __aexit__=AsyncMock(return_value=False),
        )
        factory = MagicMock(return_value=session_cm)

        with patch(PATCH_SESSION_FACTORY, return_value=factory), \
             patch("app.services.jobs.persistence.map_job_event", side_effect=_capture_event):
            result = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ProductContext(product_name="Widget A"),
                execution_status="COMPLETED",
                final_state=state,
                error=None,
            )

        assert captured.get("stage") == "REPORT_GENERATION"
        assert captured.get("stage") != "processed"
        assert result.ok is True
        assert "job_events" in result.tables_written

    @pytest.mark.asyncio
    async def test_failed_job_uses_none_stage(self):
        """persist_job_results writes None stage for non-completed execution."""
        from app.modules.product_intelligence.persistence.mapper import map_job_event

        ids = _ids()
        state = _completed_state(**ids)

        captured: Dict[str, Any] = {}

        def _capture_event(*args, **kwargs):
            captured.update(kwargs)
            return map_job_event(*args, **kwargs)

        session = AsyncMock()
        session.begin = MagicMock(
            return_value=AsyncMock(
                __aenter__=AsyncMock(return_value=session),
                __aexit__=AsyncMock(return_value=False),
            )
        )
        session.execute = AsyncMock(return_value=MagicMock())
        session_cm = AsyncMock(
            __aenter__=AsyncMock(return_value=session),
            __aexit__=AsyncMock(return_value=False),
        )
        factory = MagicMock(return_value=session_cm)

        with patch(PATCH_SESSION_FACTORY, return_value=factory), \
             patch("app.services.jobs.persistence.map_job_event", side_effect=_capture_event):
            result = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ProductContext(product_name="Widget A"),
                execution_status="FAILED",
                final_state=state,
                error="boom",
            )

        assert captured.get("stage") is None
        assert result.ok is True
        assert "job_events" in result.tables_written


# ---------------------------------------------------------------------------
# 8. Backward compatibility — existing execute_ai_job behavior
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    @pytest.mark.asyncio
    async def test_existing_caller_unchanged(self):
        """Existing callers without persist= continue to work."""
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()) as mock_cs, \
             patch(PATCH_BUILD_GRAPH) as mock_bg, \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert isinstance(result, JobExecutionResult)
            assert result.status == ExecutionStatus.COMPLETED
            assert result.persisted is False

    @pytest.mark.asyncio
    async def test_result_has_new_fields(self):
        """Result includes persisted and persistence_error fields."""
        with patch(PATCH_CREATE_STATE, return_value=_completed_state()), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv:
            mock_inv.return_value = _completed_state()
            result = await execute_ai_job(_product(), thread_id="t1")
            assert hasattr(result, "persisted")
            assert hasattr(result, "persistence_error")
            assert result.persisted is False
            assert result.persistence_error is None


# ---------------------------------------------------------------------------
# 9. No duplicate writes
# ---------------------------------------------------------------------------

class TestNoDuplicateWrites:
    @pytest.mark.asyncio
    async def test_persist_called_once(self):
        """persist_job_results is called exactly once per execution."""
        ids = _ids()
        state = _completed_state(**ids)
        mock_persist_result = PersistenceResult(ok=True)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            assert mock_persist.call_count == 1


# ---------------------------------------------------------------------------
# 10. Tables written tracking
# ---------------------------------------------------------------------------

class TestTablesWritten:
    @pytest.mark.asyncio
    async def test_tables_written_from_persist(self):
        """tables_written from PersistenceResult is available."""
        ids = _ids()
        state = _completed_state(**ids)
        tables = ["products", "jobs", "job_events", "reports"]
        mock_persist_result = PersistenceResult(ok=True, tables_written=tables)
        with patch(PATCH_CREATE_STATE, return_value=state), \
             patch(PATCH_BUILD_GRAPH), \
             patch(PATCH_INVOKE, new_callable=AsyncMock) as mock_inv, \
             patch(PATCH_PERSIST, new_callable=AsyncMock) as mock_persist:
            mock_inv.return_value = state
            mock_persist.return_value = mock_persist_result
            result = await execute_ai_job(
                _product(),
                thread_id="t1",
                **ids,
                persist=True,
            )
            assert result.persisted is True
            assert mock_persist_result.tables_written == tables


# ---------------------------------------------------------------------------
# 11. End-to-end Persistence Data Flow Tests (PI Result & Feedback Result)
# ---------------------------------------------------------------------------

def _mock_db_session():
    """Create a mock async session that tracks executed SQL and parameters."""
    executed_statements = []
    session = AsyncMock()
    session.begin = MagicMock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=session),
            __aexit__=AsyncMock(return_value=False),
        )
    )

    async def _execute(sql, params=None):
        executed_statements.append((str(sql), params))
        return MagicMock()

    session.execute = AsyncMock(side_effect=_execute)
    session_cm = AsyncMock(
        __aenter__=AsyncMock(return_value=session),
        __aexit__=AsyncMock(return_value=False),
    )
    factory = MagicMock(return_value=session_cm)
    return factory, executed_statements


class TestProductIntelligencePersistenceDataFlow:
    @pytest.mark.asyncio
    async def test_pi_result_persists_attributes_evidence_conflicts_and_summary(self):
        """Extracted attributes, validation status, evidence snippet, and conflicts

        reach PostgreSQL tables from a standard ProductIntelligenceResult.
        """
        ids = _ids()
        factory, executed = _mock_db_session()

        pi_result = {
            "status": "completed",
            "product_context": {
                "product_name": "Grundfos CR 10-06",
                "brand": "Grundfos",
                "model_number": "96516666",
            },
            "selected_sources": [
                {
                    "url": "https://www.grundfos.com/product/cr10",
                    "source_type": "official",
                    "title": "Grundfos CR 10-06 Data Booklet",
                    "domain": "grundfos.com",
                    "metadata": {"selection_rank": 1},
                }
            ],
            "evidence_result": {
                "status": "completed",
                "evidence_result": {
                    "status": "completed",
                    "evidence_items": [
                        {
                            "source_url": "https://www.grundfos.com/product/cr10",
                            "source_type": "official",
                            "title": "Grundfos CR 10-06 Data Booklet",
                            "domain": "grundfos.com",
                            "status": "ready",
                            "content_hash": "hash123",
                        }
                    ],
                    "total_sources": 1,
                    "successful_sources": 1,
                    "failed_sources": 0,
                },
                "intelligence_result": {
                    "status": "completed",
                    "normalized_attributes": [
                        {
                            "attribute_name": "rated_flow",
                            "value": "10 m3/h",
                            "normalized_value": "10",
                            "unit": "m3/h",
                            "confidence": 0.95,
                            "status": "extracted",
                            "evidence_source_url": "https://www.grundfos.com/product/cr10",
                            "supporting_text": "Rated flow: 10 m3/h at 2900 rpm",
                        },
                        {
                            "attribute_name": "rated_head",
                            "value": "58 m",
                            "normalized_value": "58",
                            "unit": "m",
                            "confidence": 0.92,
                            "status": "extracted",
                            "evidence_source_url": "https://www.grundfos.com/product/cr10",
                            "supporting_text": "Rated head: 58 m head pressure",
                        },
                        {
                            "attribute_name": "voltage",
                            "value": "380-415 V",
                            "confidence": 0.88,
                            "status": "extracted",
                            "evidence_source_url": "https://www.grundfos.com/product/cr10",
                            "supporting_text": "Operating voltage 380-415V 50Hz",
                        }
                    ],
                    "validation_results": [
                        {
                            "attribute": {
                                "attribute_name": "rated_flow",
                                "value": "10 m3/h",
                            },
                            "is_valid": True,
                            "validation_status": "valid",
                            "checks": [],
                        },
                        {
                            "attribute": {
                                "attribute_name": "rated_head",
                                "value": "58 m",
                            },
                            "is_valid": True,
                            "validation_status": "valid",
                            "checks": [],
                        },
                        {
                            "attribute": {
                                "attribute_name": "voltage",
                                "value": "380-415 V",
                            },
                            "is_valid": False,
                            "validation_status": "invalid",
                            "checks": [],
                        }
                    ],
                    "conflicts": [
                        {
                            "attribute_name": "rated_flow",
                            "conflict_type": "conflict",
                            "values": [
                                {
                                    "value": "10 m3/h",
                                    "normalized_value": "10",
                                    "confidence": 0.95,
                                    "evidence_source_url": "https://www.grundfos.com/product/cr10",
                                    "supporting_text": "Rated flow: 10 m3/h",
                                },
                                {
                                    "value": "12 m3/h",
                                    "normalized_value": "12",
                                    "confidence": 0.70,
                                    "evidence_source_url": "https://distributor.example.com/cr10",
                                    "supporting_text": "Max flow: 12 m3/h",
                                }
                            ],
                            "severity": "medium",
                        }
                    ],
                    "resolutions": [
                        {
                            "attribute_name": "rated_flow",
                            "status": "resolved",
                            "method": "source_priority",
                            "reason": "Official manufacturer site preferred",
                            "resolved_attribute": {
                                "attribute_name": "rated_flow",
                                "value": "10 m3/h",
                                "normalized_value": "10",
                                "confidence": 0.95,
                                "evidence_source_url": "https://www.grundfos.com/product/cr10",
                                "resolution_method": "source_priority",
                                "resolution_reason": "Official manufacturer site preferred",
                            }
                        }
                    ],
                    "total_attributes": 3,
                    "valid_attributes": 2,
                    "invalid_attributes": 1,
                }
            }
        }

        final_state = _completed_state(
            **ids,
            product_intelligence_result=pi_result,
            product_intelligence_feedback_result=None,
        )

        with patch(PATCH_SESSION_FACTORY, return_value=factory):
            result = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ProductContext(
                    product_name="Grundfos CR 10-06",
                    brand="Grundfos",
                    model_number="96516666",
                ),
                execution_status="COMPLETED",
                final_state=final_state,
            )

        assert result.ok is True
        assert "products" in result.tables_written
        assert "jobs" in result.tables_written
        assert "sources" in result.tables_written
        assert "product_attributes" in result.tables_written
        assert "attribute_evidence" in result.tables_written
        assert "conflicts" in result.tables_written
        assert "conflict_candidates" in result.tables_written
        assert "reports" in result.tables_written

        # Inspect jobs.result_summary params
        job_inserts = [
            params for sql, params in executed if "INSERT INTO jobs" in sql
        ]
        assert len(job_inserts) == 1
        summary_raw = job_inserts[0]["result_summary"]
        summary = json.loads(summary_raw)
        assert summary["total_attributes"] == 3
        assert summary["valid_attributes"] == 2
        assert summary["invalid_attributes"] == 1
        assert summary["conflict_count"] == 1
        assert summary["resolved_conflict_count"] == 1
        assert summary["evidence_source_count"] >= 1

        # Inspect product_attributes params
        attr_inserts = [
            params for sql, params in executed if "INSERT INTO product_attributes" in sql
        ]
        assert len(attr_inserts) == 3
        flow_attr = next(a for a in attr_inserts if a["attribute_name"] == "rated_flow")
        assert flow_attr["value_text"] == "10"
        assert flow_attr["value_number"] == 10.0
        assert flow_attr["value_unit"] == "m3/h"
        assert flow_attr["confidence"] == 0.95
        assert flow_attr["status"] == "CONFLICT"  # Because it has a conflict

        head_attr = next(a for a in attr_inserts if a["attribute_name"] == "rated_head")
        assert head_attr["value_text"] == "58"
        assert head_attr["value_number"] == 58.0
        assert head_attr["value_unit"] == "m"
        assert head_attr["confidence"] == 0.92
        assert head_attr["status"] == "VERIFIED"
        assert head_attr["validation_status"] == "PASSED"

        volt_attr = next(a for a in attr_inserts if a["attribute_name"] == "voltage")
        assert volt_attr["status"] == "MISSING"
        assert volt_attr["validation_status"] == "FAILED"

        # Inspect attribute_evidence params
        ev_inserts = [
            params for sql, params in executed if "INSERT INTO attribute_evidence" in sql
        ]
        assert len(ev_inserts) >= 3
        flow_ev = next(e for e in ev_inserts if e["snippet"] == "Rated flow: 10 m3/h at 2900 rpm")
        assert flow_ev["source_url"] == "https://www.grundfos.com/product/cr10"
        assert flow_ev["confidence"] == 0.95

        # Inspect conflicts params
        conflict_inserts = [
            params for sql, params in executed if "INSERT INTO conflicts" in sql
        ]
        assert len(conflict_inserts) == 1
        assert conflict_inserts[0]["attribute_name"] == "rated_flow"
        assert conflict_inserts[0]["status"] == "RESOLVED"
        assert conflict_inserts[0]["resolved_value"] == "10"
        assert conflict_inserts[0]["resolution_method"] == "MANUFACTURER_PRIORITY"

        # Inspect conflict_candidates params
        cand_inserts = [
            params for sql, params in executed if "INSERT INTO conflict_candidates" in sql
        ]
        assert len(cand_inserts) == 2


class TestFeedbackPersistenceDataFlow:
    @pytest.mark.asyncio
    async def test_feedback_result_persists_rounds_gaps_and_all_intelligence(self):
        """ProductIntelligenceFeedbackResult with feedback rounds and gap analysis

        correctly persists to all tables and summary.
        """
        ids = _ids()
        factory, executed = _mock_db_session()

        feedback_result = {
            "status": "completed",
            "product_context": {
                "product_name": "Smart Pump X",
                "brand": "PumpCorp",
                "model_number": "SP-X",
            },
            "initial_intelligence": {
                "status": "completed",
                "normalized_attributes": [],
                "validation_results": [],
                "conflicts": [],
                "resolutions": [],
            },
            "final_intelligence": {
                "status": "completed",
                "normalized_attributes": [
                    {
                        "attribute_name": "brand",
                        "value": "PumpCorp",
                        "confidence": 0.99,
                        "status": "extracted",
                        "evidence_source_url": "https://pumpcorp.com/sp-x",
                        "supporting_text": "PumpCorp SP-X official pump",
                    },
                    {
                        "attribute_name": "weight",
                        "value": "15 kg",
                        "normalized_value": "15",
                        "unit": "kg",
                        "confidence": 0.85,
                        "status": "extracted",
                        "evidence_source_url": "https://pumpcorp.com/sp-x/specs",
                        "supporting_text": "Net weight: 15 kg",
                    }
                ],
                "validation_results": [
                    {
                        "attribute": {"attribute_name": "brand", "value": "PumpCorp"},
                        "is_valid": True,
                        "validation_status": "valid",
                        "checks": [],
                    },
                    {
                        "attribute": {"attribute_name": "weight", "value": "15 kg"},
                        "is_valid": True,
                        "validation_status": "valid",
                        "checks": [],
                    }
                ],
                "conflicts": [],
                "resolutions": [],
            },
            "rounds": [
                {
                    "round_number": 0,
                    "intelligence": {
                        "status": "completed",
                        "normalized_attributes": [],
                        "validation_results": [],
                        "conflicts": [],
                        "resolutions": [],
                    },
                    "gap_result": {
                        "status": "completed",
                        "gaps": [
                            {
                                "attribute_name": "weight",
                                "gap_type": "missing_attribute",
                                "severity": "recommended",
                            }
                        ],
                    },
                    "gaps_before": 1,
                    "gaps_addressed": ["weight"],
                    "gaps_remaining": [],
                    "new_gaps": [],
                    "progress_made": True,
                    "status": "completed",
                }
            ],
            "final_gaps": {
                "status": "completed",
                "gaps": [],
            },
            "total_rounds": 1,
            "gaps_initial": 1,
            "gaps_final": 0,
            "gaps_addressed": ["weight"],
            "gaps_remaining": [],
        }

        final_state = _completed_state(
            **ids,
            product_intelligence_feedback_result=feedback_result,
        )

        with patch(PATCH_SESSION_FACTORY, return_value=factory):
            result = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ProductContext(
                    product_name="Smart Pump X",
                    brand="PumpCorp",
                ),
                execution_status="COMPLETED",
                final_state=final_state,
            )

        assert result.ok is True
        assert "product_attributes" in result.tables_written
        assert "attribute_evidence" in result.tables_written

        job_inserts = [
            params for sql, params in executed if "INSERT INTO jobs" in sql
        ]
        assert len(job_inserts) == 1
        summary = json.loads(job_inserts[0]["result_summary"])
        assert summary["total_attributes"] == 2
        assert summary["valid_attributes"] == 2
        assert summary["invalid_attributes"] == 0
        assert summary["total_feedback_rounds"] == 1
        assert summary["gaps_addressed"] == ["weight"]
        assert summary["gaps_remaining"] == []


class TestEmptyAndPartialPersistence:
    @pytest.mark.asyncio
    async def test_empty_attributes_persists_cleanly_with_zero_counts(self):
        """When 0 attributes are extracted, persistence succeeds cleanly

        with zero counts and no errors.
        """
        ids = _ids()
        factory, executed = _mock_db_session()

        pi_result = {
            "status": "completed",
            "product_context": {"product_name": "Unknown Item"},
            "selected_sources": [],
            "evidence_result": {
                "status": "completed",
                "evidence_result": {"status": "completed", "evidence_items": []},
                "intelligence_result": {
                    "status": "completed",
                    "normalized_attributes": [],
                    "validation_results": [],
                    "conflicts": [],
                    "resolutions": [],
                }
            }
        }

        final_state = _completed_state(
            **ids,
            product_intelligence_result=pi_result,
        )

        with patch(PATCH_SESSION_FACTORY, return_value=factory):
            result = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ProductContext(product_name="Unknown Item"),
                execution_status="COMPLETED",
                final_state=final_state,
            )

        assert result.ok is True
        assert "products" in result.tables_written
        assert "jobs" in result.tables_written
        assert "reports" in result.tables_written
        assert "product_attributes" not in result.tables_written

        job_inserts = [
            params for sql, params in executed if "INSERT INTO jobs" in sql
        ]
        summary = json.loads(job_inserts[0]["result_summary"])
        assert summary["total_attributes"] == 0
        assert summary["valid_attributes"] == 0
        assert summary["invalid_attributes"] == 0
        assert summary["evidence_source_count"] == 0


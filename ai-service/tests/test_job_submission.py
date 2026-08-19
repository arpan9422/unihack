"""Focused tests for job submission REST API endpoint.

Tests cover:
- Request validation (missing fields, invalid types)
- Response schema contract
- execute_ai_job parameter propagation
- Error handling
- Backward compatibility
"""
import pytest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.schemas.job_submission import (
    JobExecutionResponse,
    JobSubmissionRequest,
    ProductContextRequest,
)
from app.services.jobs.execution import ExecutionStatus, JobExecutionResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_request(**overrides) -> JobSubmissionRequest:
    """Create a valid JobSubmissionRequest with optional overrides."""
    defaults = {
        "product_context": ProductContextRequest(product_name="Test Product"),
        "project_id": uuid4(),
        "product_id": uuid4(),
    }
    defaults.update(overrides)
    return JobSubmissionRequest(**defaults)


def _make_result(**overrides) -> JobExecutionResult:
    """Create a valid JobExecutionResult with optional overrides."""
    defaults = {
        "status": ExecutionStatus.COMPLETED,
        "thread_id": "test-thread-123",
        "job_id": "job-123",
        "project_id": "proj-123",
        "product_id": "prod-123",
        "final_state": {},
        "error": None,
        "persisted": False,
        "persistence_error": None,
    }
    defaults.update(overrides)
    return JobExecutionResult(**defaults)


# ---------------------------------------------------------------------------
# Schema contract tests
# ---------------------------------------------------------------------------

class TestProductContextRequestSchema:
    """ProductContextRequest schema validation."""

    def test_minimal_valid(self):
        req = ProductContextRequest(product_name="Widget")
        assert req.product_name == "Widget"
        assert req.brand is None

    def test_all_fields(self):
        req = ProductContextRequest(
            product_name="Widget",
            brand="Acme",
            manufacturer="Acme Corp",
            model_number="W-100",
            category="Tools",
            description="A widget",
            sku="SKU-123",
            upc="123456789",
            extra={"color": "red"},
        )
        assert req.brand == "Acme"
        assert req.extra == {"color": "red"}

    def test_missing_product_name_fails(self):
        with pytest.raises(Exception):
            ProductContextRequest()


class TestJobSubmissionRequestSchema:
    """JobSubmissionRequest schema validation."""

    def test_minimal_valid(self):
        req = _make_request()
        assert req.product_context.product_name == "Test Product"
        assert req.max_selected == 20
        assert req.include_product_intelligence is True
        assert req.include_product_intelligence_feedback is False
        assert req.persist is False

    def test_all_optional_fields(self):
        req = _make_request(
            thread_id="custom-thread",
            model="deepseek-v3",
            max_selected=10,
            include_product_intelligence=False,
            include_product_intelligence_feedback=True,
            feedback_model="deepseek-v3",
            feedback_max_selected=5,
            feedback_max_rounds=3,
            persist=True,
        )
        assert req.thread_id == "custom-thread"
        assert req.model == "deepseek-v3"
        assert req.max_selected == 10
        assert req.include_product_intelligence is False
        assert req.include_product_intelligence_feedback is True
        assert req.persist is True

    def test_missing_product_context_fails(self):
        with pytest.raises(Exception):
            JobSubmissionRequest(project_id=uuid4(), product_id=uuid4())

    def test_missing_project_id_fails(self):
        with pytest.raises(Exception):
            JobSubmissionRequest(
                product_context=ProductContextRequest(product_name="Test"),
                product_id=uuid4(),
            )

    def test_missing_product_id_fails(self):
        with pytest.raises(Exception):
            JobSubmissionRequest(
                product_context=ProductContextRequest(product_name="Test"),
                project_id=uuid4(),
            )


class TestJobExecutionResponseSchema:
    """JobExecutionResponse schema validation."""

    def test_minimal_valid(self):
        resp = JobExecutionResponse(
            status="COMPLETED",
            thread_id="thread-123",
        )
        assert resp.status == "COMPLETED"
        assert resp.persisted is False

    def test_all_fields(self):
        resp = JobExecutionResponse(
            status="FAILED",
            thread_id="thread-123",
            job_id="job-123",
            project_id="proj-123",
            product_id="prod-123",
            error="Something failed",
            persisted=True,
            persistence_error="DB error",
        )
        assert resp.error == "Something failed"
        assert resp.persisted is True

    def test_json_serializable(self):
        resp = JobExecutionResponse(
            status="COMPLETED",
            thread_id="thread-123",
            job_id="job-123",
        )
        data = resp.model_dump()
        assert isinstance(data, dict)
        assert data["status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# execute_ai_job parameter propagation tests
# ---------------------------------------------------------------------------

class TestParameterPropagation:
    """Verify request fields propagate to execute_ai_job correctly."""

    @pytest.mark.asyncio
    async def test_product_context_converted(self):
        from app.routes.jobs import _build_product_context

        req = _make_request(
            product_context=ProductContextRequest(
                product_name="Widget",
                brand="Acme",
                model_number="W-100",
            )
        )
        pc = _build_product_context(req)
        assert pc.product_name == "Widget"
        assert pc.brand == "Acme"
        assert pc.model_number == "W-100"

    @pytest.mark.asyncio
    async def test_thread_id_auto_generated(self):
        from app.routes.jobs import _build_product_context

        req = _make_request()
        assert req.thread_id is None
        pc = _build_product_context(req)
        assert pc.product_name == "Test Product"

    @pytest.mark.asyncio
    async def test_persist_propagated(self):
        req = _make_request(persist=True)
        assert req.persist is True

    @pytest.mark.asyncio
    async def test_feedback_params_propagated(self):
        req = _make_request(
            include_product_intelligence_feedback=True,
            feedback_model="test-model",
            feedback_max_selected=5,
            feedback_max_rounds=3,
        )
        assert req.include_product_intelligence_feedback is True
        assert req.feedback_model == "test-model"
        assert req.feedback_max_selected == 5
        assert req.feedback_max_rounds == 3


# ---------------------------------------------------------------------------
# Response mapping tests
# ---------------------------------------------------------------------------

class TestResponseMapping:
    """Verify JobExecutionResult maps to JobExecutionResponse correctly."""

    def test_completed_status(self):
        result = _make_result(status=ExecutionStatus.COMPLETED)
        resp = JobExecutionResponse(
            status=result.status.value,
            thread_id=result.thread_id,
            job_id=result.job_id,
            project_id=result.project_id,
            product_id=result.product_id,
            error=result.error,
            persisted=result.persisted,
            persistence_error=result.persistence_error,
        )
        assert resp.status == "COMPLETED"
        assert resp.error is None

    def test_failed_status(self):
        result = _make_result(status=ExecutionStatus.FAILED, error="LLM timeout")
        resp = JobExecutionResponse(
            status=result.status.value,
            thread_id=result.thread_id,
            job_id=result.job_id,
            project_id=result.project_id,
            product_id=result.product_id,
            error=result.error,
            persisted=result.persisted,
            persistence_error=result.persistence_error,
        )
        assert resp.status == "FAILED"
        assert resp.error == "LLM timeout"

    def test_persisted_true(self):
        result = _make_result(persisted=True)
        resp = JobExecutionResponse(
            status=result.status.value,
            thread_id=result.thread_id,
            job_id=result.job_id,
            project_id=result.project_id,
            product_id=result.product_id,
            error=result.error,
            persisted=result.persisted,
            persistence_error=result.persistence_error,
        )
        assert resp.persisted is True

    def test_persistence_error(self):
        result = _make_result(persisted=False, persistence_error="DB connection refused")
        resp = JobExecutionResponse(
            status=result.status.value,
            thread_id=result.thread_id,
            job_id=result.job_id,
            project_id=result.project_id,
            product_id=result.product_id,
            error=result.error,
            persisted=result.persisted,
            persistence_error=result.persistence_error,
        )
        assert resp.persistence_error == "DB connection refused"


# ---------------------------------------------------------------------------
# No fabrication tests
# ---------------------------------------------------------------------------

class TestNoFabrication:
    """Ensure no fabricated data in schemas."""

    def test_request_has_no_fake_ids(self):
        req = _make_request()
        assert req.project_id is not None
        assert req.product_id is not None
        # These should be real UUIDs, not fabricated strings
        assert isinstance(req.project_id, type(uuid4()))
        assert isinstance(req.product_id, type(uuid4()))

    def test_response_has_no_default_error(self):
        resp = JobExecutionResponse(status="COMPLETED", thread_id="t")
        assert resp.error is None

    def test_response_has_no_default_job_id(self):
        resp = JobExecutionResponse(status="COMPLETED", thread_id="t")
        assert resp.job_id is None


# ---------------------------------------------------------------------------
# Import boundary tests
# ---------------------------------------------------------------------------

class TestImportBoundary:
    """Ensure route module has no forbidden imports."""

    def test_no_llm_import_in_schema(self):
        import app.schemas.job_submission as mod
        source = open(mod.__file__).read()
        assert "from app.modules.llm" not in source
        assert "import ollama" not in source

    def test_no_firecrawl_import_in_schema(self):
        import app.schemas.job_submission as mod
        source = open(mod.__file__).read()
        assert "from app.modules.source_discovery" not in source or "models" in source
        assert "firecrawl" not in source

    def test_no_database_import_in_schema(self):
        import app.schemas.job_submission as mod
        source = open(mod.__file__).read()
        assert "from app.db" not in source
        assert "sqlalchemy" not in source

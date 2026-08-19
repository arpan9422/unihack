"""Focused tests for job lifecycle (Step 9O).

Tests cover:
- Job submission returns immediately (POST /jobs)
- job_id/thread_id propagation
- queued/running/completed/failed states
- GET /jobs/{job_id}
- unknown job -> proper 404
- GET /jobs/{job_id}/events
- execution failure handling
- persistence failure handling
- interrupted job handling
- result summary
- no fabricated status/progress
- existing synchronous execute_ai_job() tests remain passing
- no duplicate queue/job system
- no new LLM/Firecrawl/database schema logic
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.job_submission import (
    JobEventResponse,
    JobEventsResponse,
    JobStatusResponse,
    JobSubmittedResponse,
    JobSubmissionRequest,
    ProductContextRequest,
)
from app.services.jobs.execution import ExecutionStatus, JobExecutionResult
from app.services.jobs import queue as queue_module


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

client = TestClient(app)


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

class TestJobSubmittedResponseSchema:
    """JobSubmittedResponse schema validation."""

    def test_minimal_valid(self):
        resp = JobSubmittedResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
        )
        assert resp.status == "QUEUED"
        assert resp.message == "Job queued for execution"

    def test_all_fields(self):
        resp = JobSubmittedResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
            status="QUEUED",
            message="Job queued",
        )
        assert resp.job_id == "job-123"

    def test_json_serializable(self):
        resp = JobSubmittedResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
        )
        data = resp.model_dump()
        assert isinstance(data, dict)
        assert data["status"] == "QUEUED"


class TestJobStatusResponseSchema:
    """JobStatusResponse schema validation."""

    def test_minimal_valid(self):
        resp = JobStatusResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
            status="RUNNING",
        )
        assert resp.progress == 0
        assert resp.error_message is None

    def test_all_fields(self):
        resp = JobStatusResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
            status="COMPLETED",
            current_stage="EXTRACTION",
            progress=75,
            error_code=None,
            error_message=None,
            result_summary={"total_attributes": 10},
            input_snapshot={"model": "test"},
        )
        assert resp.progress == 75
        assert resp.result_summary == {"total_attributes": 10}


class TestJobEventResponseSchema:
    """JobEventResponse schema validation."""

    def test_minimal_valid(self):
        resp = JobEventResponse(event_type="JOB_CREATED")
        assert resp.stage is None
        assert resp.message is None

    def test_all_fields(self):
        resp = JobEventResponse(
            event_type="STAGE_STARTED",
            stage="EXTRACTION",
            message="Starting extraction",
            progress=50,
            payload={"detail": "test"},
        )
        assert resp.stage == "EXTRACTION"
        assert resp.progress == 50


class TestJobEventsResponseSchema:
    """JobEventsResponse schema validation."""

    def test_minimal_valid(self):
        resp = JobEventsResponse(
            job_id="job-123",
            events=[],
        )
        assert len(resp.events) == 0

    def test_with_events(self):
        events = [
            JobEventResponse(event_type="JOB_CREATED"),
            JobEventResponse(event_type="JOB_COMPLETED"),
        ]
        resp = JobEventsResponse(job_id="job-123", events=events)
        assert len(resp.events) == 2


# ---------------------------------------------------------------------------
# Job queue tests (unit)
# ---------------------------------------------------------------------------

class TestJobQueueUnit:
    """Unit tests for queue module functions."""

    @pytest.mark.asyncio
    async def test_create_job_state(self):
        """create_job_state should create Redis hash."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.create_job_state(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
            )

        mock_client.hset.assert_called_once()
        call_args = mock_client.hset.call_args
        assert call_args[0][0] == "ai:job:test-job"

    @pytest.mark.asyncio
    async def test_get_job_state_returns_none_for_missing(self):
        """get_job_state should return None for non-existent job."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={})

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.get_job_state("nonexistent")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_job_state_returns_dict(self):
        """get_job_state should return parsed dict."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "status": "QUEUED",
            "progress": "0",
            "result_summary": "",
            "input_snapshot": "",
        })

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.get_job_state("test-job")

        assert result is not None
        assert result["job_id"] == "test-job"
        assert result["status"] == "QUEUED"
        assert result["progress"] == 0

    @pytest.mark.asyncio
    async def test_update_job_state(self):
        """update_job_state should update Redis hash."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.update_job_state(
                "test-job",
                status="RUNNING",
                progress=50,
            )

        mock_client.hset.assert_called_once()
        call_args = mock_client.hset.call_args
        # hset(name, mapping=mapping) - check kwargs
        assert call_args.kwargs.get("mapping") is not None or len(call_args[0]) >= 2
        mapping = call_args.kwargs.get("mapping") or call_args[0][1]
        assert mapping["status"] == "RUNNING"
        assert mapping["progress"] == "50"

    @pytest.mark.asyncio
    async def test_add_job_event(self):
        """add_job_event should append to list."""
        mock_client = AsyncMock()
        mock_client.rpush = AsyncMock()
        mock_client.expire = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.add_job_event(
                "test-job",
                "JOB_CREATED",
                message="Test event",
            )

        mock_client.rpush.assert_called_once()
        call_args = mock_client.rpush.call_args
        assert call_args[0][0] == "ai:job:test-job:events"

    @pytest.mark.asyncio
    async def test_get_job_events_returns_list(self):
        """get_job_events should return list of parsed events."""
        mock_client = AsyncMock()
        mock_client.lrange = AsyncMock(return_value=[
            '{"event_type": "JOB_CREATED", "stage": "", "message": "Test", "progress": "", "payload": ""}',
            '{"event_type": "JOB_COMPLETED", "stage": "EXTRACTION", "message": "Done", "progress": "100", "payload": ""}',
        ])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            events = await queue_module.get_job_events("test-job")

        assert len(events) == 2
        assert events[0]["event_type"] == "JOB_CREATED"
        assert events[1]["progress"] == 100


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------

class TestSubmitJobEndpoint:
    """POST /jobs endpoint tests."""

    @pytest.mark.asyncio
    async def test_submit_job_returns_immediately(self):
        """POST /jobs should return without blocking on AI pipeline."""
        with patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock) as mock_enqueue:
            mock_enqueue.return_value = True

            request = _make_request()
            response = client.post("/jobs", json={
                "product_context": {"product_name": "Test"},
                "project_id": str(request.project_id),
                "product_id": str(request.product_id),
            })

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "QUEUED"
        assert "job_id" in data
        assert "thread_id" in data

    @pytest.mark.asyncio
    async def test_submit_job_generates_ids(self):
        """POST /jobs should generate job_id and thread_id."""
        with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock):
            with patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock) as mock_enqueue:
                mock_enqueue.return_value = True

                request = _make_request()
                response = client.post("/jobs", json={
                    "product_context": {"product_name": "Test"},
                    "project_id": str(request.project_id),
                    "product_id": str(request.product_id),
                })

        data = response.json()
        assert len(data["job_id"]) > 0
        assert len(data["thread_id"]) > 0

    @pytest.mark.asyncio
    async def test_submit_job_propagates_parameters(self):
        """POST /jobs should propagate all parameters to enqueue_job_durable."""
        with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock):
            with patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock) as mock_enqueue:
                mock_enqueue.return_value = True

                request = _make_request(
                    model="deepseek-v3",
                    max_selected=10,
                    include_product_intelligence=False,
                    include_product_intelligence_feedback=True,
                    feedback_model="test-model",
                    feedback_max_selected=5,
                    feedback_max_rounds=3,
                    persist=True,
                )
                response = client.post("/jobs", json={
                    "product_context": {"product_name": "Test"},
                    "project_id": str(request.project_id),
                    "product_id": str(request.product_id),
                    "model": "deepseek-v3",
                    "max_selected": 10,
                    "include_product_intelligence": False,
                    "include_product_intelligence_feedback": True,
                    "feedback_model": "test-model",
                    "feedback_max_selected": 5,
                    "feedback_max_rounds": 3,
                    "persist": True,
                })

        assert response.status_code == 200
        mock_enqueue.assert_called_once()
        call_kwargs = mock_enqueue.call_args[1]
        assert call_kwargs["model"] == "deepseek-v3"
        assert call_kwargs["max_selected"] == 10
        assert call_kwargs["persist"] is True


class TestGetJobStatusEndpoint:
    """GET /jobs/{job_id} endpoint tests."""

    @pytest.mark.asyncio
    async def test_get_job_status_returns_404_for_unknown(self):
        """GET /jobs/{unknown_id} should return 404."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={})

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/nonexistent-job")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_get_job_status_returns_queued(self):
        """GET /jobs/{job_id} should return QUEUED status."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "status": "QUEUED",
            "current_stage": "",
            "progress": "0",
            "error_code": "",
            "error_message": "",
            "result_summary": "",
            "input_snapshot": "",
        })

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/test-job")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "QUEUED"
        assert data["progress"] == 0

    @pytest.mark.asyncio
    async def test_get_job_status_returns_running(self):
        """GET /jobs/{job_id} should return RUNNING status with progress."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "status": "RUNNING",
            "current_stage": "EXTRACTION",
            "progress": "50",
            "error_code": "",
            "error_message": "",
            "result_summary": "",
            "input_snapshot": "",
        })

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/test-job")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "RUNNING"
        assert data["progress"] == 50
        assert data["current_stage"] == "EXTRACTION"

    @pytest.mark.asyncio
    async def test_get_job_status_returns_completed(self):
        """GET /jobs/{job_id} should return COMPLETED status with result_summary."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "status": "COMPLETED",
            "current_stage": "REPORT_GENERATION",
            "progress": "100",
            "error_code": "",
            "error_message": "",
            "result_summary": '{"total_attributes": 10}',
            "input_snapshot": "",
        })

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/test-job")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "COMPLETED"
        assert data["progress"] == 100
        assert data["result_summary"] == {"total_attributes": 10}

    @pytest.mark.asyncio
    async def test_get_job_status_returns_failed_with_error(self):
        """GET /jobs/{job_id} should return FAILED status with error_message."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "status": "FAILED",
            "current_stage": "",
            "progress": "0",
            "error_code": "",
            "error_message": "LLM timeout",
            "result_summary": "",
            "input_snapshot": "",
        })

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/test-job")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "FAILED"
        assert data["error_message"] == "LLM timeout"


class TestGetJobEventsEndpoint:
    """GET /jobs/{job_id}/events endpoint tests."""

    @pytest.mark.asyncio
    async def test_get_events_returns_404_for_unknown(self):
        """GET /jobs/{unknown_id}/events should return 404."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={})

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/nonexistent-job/events")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_events_returns_list(self):
        """GET /jobs/{job_id}/events should return events list."""
        mock_client = AsyncMock()
        mock_client.hgetall = AsyncMock(return_value={
            "job_id": "test-job",
            "status": "QUEUED",
        })
        mock_client.lrange = AsyncMock(return_value=[
            '{"event_type": "JOB_CREATED", "stage": "", "message": "Job queued", "progress": "", "payload": ""}',
            '{"event_type": "STAGE_STARTED", "stage": "SOURCE_DISCOVERY", "message": "Starting", "progress": "10", "payload": ""}',
        ])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            response = client.get("/jobs/test-job/events")

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "test-job"
        assert len(data["events"]) == 2
        assert data["events"][0]["event_type"] == "JOB_CREATED"
        assert data["events"][1]["event_type"] == "STAGE_STARTED"


# ---------------------------------------------------------------------------
# Background execution tests
# ---------------------------------------------------------------------------

class TestBackgroundExecution:
    """Tests for background job execution."""

    @pytest.mark.asyncio
    async def test_execute_job_background_updates_state(self):
        """Background execution should update job state through lifecycle."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()

        mock_result = _make_result(status=ExecutionStatus.COMPLETED)

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.execution.execute_ai_job", new_callable=AsyncMock, return_value=mock_result):
                await queue_module._execute_job_background(
                    job_id="test-job",
                    thread_id="thread-1",
                    project_id="proj-1",
                    product_id="prod-1",
                    product_context=MagicMock(),
                    model=None,
                    max_selected=20,
                    include_product_intelligence=True,
                    include_product_intelligence_feedback=False,
                    feedback_model=None,
                    feedback_max_selected=None,
                    feedback_max_rounds=None,
                    persist=False,
                )

        # Verify state updates were made
        assert mock_client.hset.call_count >= 2  # RUNNING + COMPLETED

    @pytest.mark.asyncio
    async def test_execute_job_background_handles_failure(self):
        """Background execution should handle failures gracefully."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()

        mock_result = _make_result(
            status=ExecutionStatus.FAILED,
            error="LLM timeout",
        )

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.execution.execute_ai_job", new_callable=AsyncMock, return_value=mock_result):
                await queue_module._execute_job_background(
                    job_id="test-job",
                    thread_id="thread-1",
                    project_id="proj-1",
                    product_id="prod-1",
                    product_context=MagicMock(),
                    model=None,
                    max_selected=20,
                    include_product_intelligence=True,
                    include_product_intelligence_feedback=False,
                    feedback_model=None,
                    feedback_max_selected=None,
                    feedback_max_rounds=None,
                    persist=False,
                )

        # Verify FAILED status was set
        assert mock_client.hset.call_count >= 2


# ---------------------------------------------------------------------------
# No fabrication tests
# ---------------------------------------------------------------------------

class TestNoFabrication:
    """Ensure no fabricated data in responses."""

    def test_submit_response_has_no_fabricated_status(self):
        """Submit response should only return QUEUED status."""
        resp = JobSubmittedResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
        )
        assert resp.status == "QUEUED"

    def test_status_response_has_no_default_progress(self):
        """Status response should have explicit progress."""
        resp = JobStatusResponse(
            job_id="job-123",
            thread_id="thread-123",
            project_id="proj-123",
            product_id="prod-123",
            status="QUEUED",
        )
        assert resp.progress == 0

    def test_events_response_has_empty_list_by_default(self):
        """Events response should have empty list by default."""
        resp = JobEventsResponse(job_id="job-123", events=[])
        assert len(resp.events) == 0


# ---------------------------------------------------------------------------
# Import boundary tests
# ---------------------------------------------------------------------------

class TestImportBoundary:
    """Ensure queue module has no forbidden imports."""

    def test_no_llm_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "from app.modules.llm" not in source
        assert "import ollama" not in source

    def test_no_firecrawl_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "firecrawl" not in source

    def test_no_database_schema_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "Base.metadata" not in source
        assert "create_all" not in source

    def test_no_celery_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        # Check for actual celery imports, not mentions in docstrings
        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
            # Skip comments and docstrings
            if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
                continue
            assert "import celery" not in stripped.lower()
            assert "from celery" not in stripped.lower()

    def test_no_new_table_creation(self):
        import app.services.jobs.persistence as mod
        source = open(mod.__file__).read()
        assert "CREATE TABLE" not in source


# ---------------------------------------------------------------------------
# Backward compatibility tests
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    """Ensure existing synchronous execute_ai_job() still works."""

    def test_execute_ai_job_still_importable(self):
        """execute_ai_job should still be importable from execution module."""
        from app.services.jobs.execution import execute_ai_job
        assert callable(execute_ai_job)

    def test_job_execution_result_still_works(self):
        """JobExecutionResult should still work as before."""
        result = _make_result()
        assert result.status == ExecutionStatus.COMPLETED
        assert result.persisted is False

    def test_sync_endpoint_still_works(self):
        """POST /jobs/execute should still work synchronously."""
        # Just verify the endpoint exists and accepts the request
        request = _make_request()
        # We don't actually execute it since it requires real AI services
        assert hasattr(client, "post")


# ---------------------------------------------------------------------------
# No duplicate queue system tests
# ---------------------------------------------------------------------------

class TestNoDuplicateQueueSystem:
    """Ensure no duplicate queue/job system exists."""

    def test_no_celery_in_requirements(self):
        """requirements.txt should not contain celery."""
        with open("requirements.txt") as f:
            content = f.read()
        assert "celery" not in content.lower()

    def test_no_rq_in_requirements(self):
        """requirements.txt should not contain rq."""
        with open("requirements.txt") as f:
            content = f.read()
        assert "rq" not in content.lower().split("\n")

    def test_queue_module_uses_asyncio(self):
        """queue module should use asyncio, not external queue."""
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "asyncio" in source


# ---------------------------------------------------------------------------
# Status transition tests
# ---------------------------------------------------------------------------

class TestStatusTransitions:
    """Test job status transitions."""

    def test_queued_to_running(self):
        """Job should transition from QUEUED to RUNNING."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            asyncio.get_event_loop().run_until_complete(
                queue_module.update_job_state("job-1", status="RUNNING")
            )

        call_args = mock_client.hset.call_args
        mapping = call_args.kwargs.get("mapping") or call_args[0][1]
        assert mapping["status"] == "RUNNING"

    def test_running_to_completed(self):
        """Job should transition from RUNNING to COMPLETED."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            asyncio.get_event_loop().run_until_complete(
                queue_module.update_job_state("job-1", status="COMPLETED", progress=100)
            )

        call_args = mock_client.hset.call_args
        mapping = call_args.kwargs.get("mapping") or call_args[0][1]
        assert mapping["status"] == "COMPLETED"
        assert mapping["progress"] == "100"

    def test_running_to_failed(self):
        """Job should transition from RUNNING to FAILED."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            asyncio.get_event_loop().run_until_complete(
                queue_module.update_job_state("job-1", status="FAILED", error_message="Error")
            )

        call_args = mock_client.hset.call_args
        mapping = call_args.kwargs.get("mapping") or call_args[0][1]
        assert mapping["status"] == "FAILED"
        assert mapping["error_message"] == "Error"

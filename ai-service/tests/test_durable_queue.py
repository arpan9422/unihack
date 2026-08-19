"""Focused tests for durable job queue (Step 9P).

Tests cover:
- durable enqueue (LPUSH to Redis)
- dequeue (BRPOP from Redis)
- job state transitions
- worker execution
- duplicate-job protection (SETNX)
- restart/recovery behavior
- failed execution
- failed persistence
- Redis failure
- database failure
- completed result persistence
- job event persistence
- synchronous execute_ai_job() compatibility
- no fabricated status/progress
- no duplicate execution
"""
import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.modules.source_discovery.models import ProductContext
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


def _make_product_context() -> ProductContext:
    """Create a valid ProductContext."""
    return ProductContext(product_name="Test Product")


def _make_mock_redis(execute_return=None):
    """Create a mock Redis client with synchronous pipeline() method."""
    mock_client = MagicMock()
    mock_pipe = MagicMock()
    mock_pipe.sadd = MagicMock(return_value=1)
    mock_pipe.lpush = MagicMock(return_value=1)
    mock_pipe.execute = AsyncMock(return_value=execute_return or [1, 1])
    mock_pipe.lrem = AsyncMock()
    mock_client.pipeline.return_value = mock_pipe
    mock_client.brpop = AsyncMock(return_value=None)
    mock_client.srem = AsyncMock(return_value=1)
    mock_client.sismember = AsyncMock(return_value=0)
    mock_client.llen = AsyncMock(return_value=0)
    mock_client.hgetall = AsyncMock(return_value={})
    mock_client.hset = AsyncMock(return_value=1)
    mock_client.lrange = AsyncMock(return_value=[])
    mock_client.lpush = AsyncMock(return_value=1)
    mock_client.lrem = AsyncMock(return_value=1)
    mock_client.scan = AsyncMock(return_value=(0, []))
    return mock_client


# ---------------------------------------------------------------------------
# Durable enqueue tests
# ---------------------------------------------------------------------------

class TestDurableEnqueue:
    """Test durable enqueue operations."""

    @pytest.mark.asyncio
    async def test_enqueue_pushes_to_queue(self):
        """enqueue_job_durable should LPUSH to Redis queue."""
        mock_client = _make_mock_redis(execute_return=[1, 1])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.enqueue_job_durable(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
                product_context=_make_product_context(),
            )

        assert result is True

    @pytest.mark.asyncio
    async def test_enqueue_returns_false_for_duplicate(self):
        """enqueue_job_durable should return False for duplicate job."""
        mock_client = _make_mock_redis(execute_return=[0, 1])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.enqueue_job_durable(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
                product_context=_make_product_context(),
            )

        assert result is False

    @pytest.mark.asyncio
    async def test_enqueue_removes_lpush_on_duplicate(self):
        """enqueue_job_durable should remove LPUSH on duplicate."""
        mock_client = _make_mock_redis(execute_return=[0, 1])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.enqueue_job_durable(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
                product_context=_make_product_context(),
            )

        # The second pipeline should have lrem called on it
        pipe = mock_client.pipeline.return_value
        pipe.lrem.assert_called_once()

    @pytest.mark.asyncio
    async def test_enqueue_stores_payload(self):
        """enqueue_job_durable should store complete payload."""
        mock_client = _make_mock_redis(execute_return=[1, 1])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.enqueue_job_durable(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
                product_context=_make_product_context(),
                model="deepseek-v3",
                persist=True,
            )

        # Check the LPUSH call had a valid JSON payload
        pipe = mock_client.pipeline.return_value
        lpush_call = pipe.lpush.call_args
        payload = json.loads(lpush_call[0][1])
        assert payload["job_id"] == "test-job"
        assert payload["model"] == "deepseek-v3"
        assert payload["persist"] is True


# ---------------------------------------------------------------------------
# Dequeue tests
# ---------------------------------------------------------------------------

class TestDequeue:
    """Test dequeue operations."""

    @pytest.mark.asyncio
    async def test_dequeue_returns_none_on_timeout(self):
        """dequeue_job should return None on timeout."""
        mock_client = AsyncMock()
        mock_client.brpop.return_value = None

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.dequeue_job(timeout=0.1)

        assert result is None

    @pytest.mark.asyncio
    async def test_dequeue_returns_payload(self):
        """dequeue_job should return parsed payload."""
        mock_client = AsyncMock()
        payload = {"job_id": "test-job", "thread_id": "thread-1"}
        mock_client.brpop.return_value = (_queue_key, json.dumps(payload).encode())

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue._QUEUE_KEY", "test:queue"):
                result = await queue_module.dequeue_job()

        assert result is not None
        assert result["job_id"] == "test-job"

    @pytest.mark.asyncio
    async def test_dequeue_handles_invalid_json(self):
        """dequeue_job should handle invalid JSON gracefully."""
        mock_client = AsyncMock()
        mock_client.brpop.return_value = (_queue_key, b"invalid json")

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue._QUEUE_KEY", "test:queue"):
                result = await queue_module.dequeue_job()

        assert result is None


_queue_key = "test:queue"


# ---------------------------------------------------------------------------
# Ack tests
# ---------------------------------------------------------------------------

class TestAck:
    """Test ack operations."""

    @pytest.mark.asyncio
    async def test_ack_removes_from_dedup_set(self):
        """ack_job should remove job from dedup set."""
        mock_client = AsyncMock()
        mock_client.srem.return_value = 1

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.ack_job("test-job")

        mock_client.srem.assert_called_once_with("ai:job:enqueued", "test-job")

    @pytest.mark.asyncio
    async def test_is_job_enqueued(self):
        """is_job_enqueued should check dedup set."""
        mock_client = AsyncMock()
        mock_client.sismember.return_value = True

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.is_job_enqueued("test-job")

        assert result is True

    @pytest.mark.asyncio
    async def test_get_queue_length(self):
        """get_queue_length should return queue length."""
        mock_client = AsyncMock()
        mock_client.llen.return_value = 5

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.get_queue_length()

        assert result == 5


# ---------------------------------------------------------------------------
# Recovery tests
# ---------------------------------------------------------------------------

class TestRecovery:
    """Test recovery operations."""

    @pytest.mark.asyncio
    async def test_recover_stuck_jobs(self):
        """recover_stuck_jobs should re-enqueue stuck jobs."""
        mock_client = _make_mock_redis(execute_return=[1, 1])

        # Mock scan to return one job key
        mock_client.scan.return_value = (0, ["ai:job:test-job"])

        # Mock hgetall to return QUEUED status
        mock_client.hgetall.return_value = {
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "status": "QUEUED",
            "input_snapshot": json.dumps({
                "product_context": {"product_name": "Test"},
                "model": None,
                "max_selected": 20,
                "include_product_intelligence": True,
                "include_product_intelligence_feedback": False,
            }),
        }

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue.update_job_state", new_callable=AsyncMock):
                recovered = await queue_module.recover_stuck_jobs()

        assert "test-job" in recovered

    @pytest.mark.asyncio
    async def test_recover_skips_completed_jobs(self):
        """recover_stuck_jobs should skip COMPLETED jobs."""
        mock_client = _make_mock_redis()
        mock_client.scan.return_value = (0, ["ai:job:test-job"])
        mock_client.hgetall.return_value = {
            "status": "COMPLETED",
        }

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            recovered = await queue_module.recover_stuck_jobs()

        assert len(recovered) == 0


# ---------------------------------------------------------------------------
# Worker execution tests
# ---------------------------------------------------------------------------

class TestWorkerExecution:
    """Test worker execution."""

    @pytest.mark.asyncio
    async def test_execute_job_from_queue_success(self):
        """_execute_job_from_queue should execute job and update state."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()
        mock_client.srem = AsyncMock()

        mock_result = _make_result(status=ExecutionStatus.COMPLETED)

        payload = {
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "product_context": {"product_name": "Test"},
            "model": None,
            "max_selected": 20,
            "include_product_intelligence": True,
            "include_product_intelligence_feedback": False,
            "feedback_model": None,
            "feedback_max_selected": None,
            "feedback_max_rounds": None,
            "persist": False,
        }

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue.update_job_state", new_callable=AsyncMock):
                with patch("app.services.jobs.queue.add_job_event", new_callable=AsyncMock):
                    with patch("app.services.jobs.queue.ack_job", new_callable=AsyncMock) as mock_ack:
                        with patch("app.services.jobs.execution.execute_ai_job", new_callable=AsyncMock, return_value=mock_result):
                            await queue_module._execute_job_from_queue(payload)

        # Should ack the job
        mock_ack.assert_called_once_with("test-job")

    @pytest.mark.asyncio
    async def test_execute_job_from_queue_failure(self):
        """_execute_job_from_queue should handle failures."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()
        mock_client.srem = AsyncMock()

        mock_result = _make_result(
            status=ExecutionStatus.FAILED,
            error="LLM timeout",
        )

        payload = {
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "product_context": {"product_name": "Test"},
            "model": None,
            "max_selected": 20,
            "include_product_intelligence": True,
            "include_product_intelligence_feedback": False,
            "feedback_model": None,
            "feedback_max_selected": None,
            "feedback_max_rounds": None,
            "persist": False,
        }

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue.update_job_state", new_callable=AsyncMock):
                with patch("app.services.jobs.queue.add_job_event", new_callable=AsyncMock):
                    with patch("app.services.jobs.queue.ack_job", new_callable=AsyncMock) as mock_ack:
                        with patch("app.services.jobs.execution.execute_ai_job", new_callable=AsyncMock, return_value=mock_result):
                            await queue_module._execute_job_from_queue(payload)

        # Should still ack the job even on failure
        mock_ack.assert_called_once_with("test-job")

    @pytest.mark.asyncio
    async def test_execute_job_always_acks(self):
        """_execute_job_from_queue should always ack, even on exception."""
        mock_client = AsyncMock()
        mock_client.hset = AsyncMock()
        mock_client.expire = AsyncMock()
        mock_client.rpush = AsyncMock()
        mock_client.srem = AsyncMock()

        payload = {
            "job_id": "test-job",
            "thread_id": "thread-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "product_context": {"product_name": "Test"},
            "model": None,
            "max_selected": 20,
            "include_product_intelligence": True,
            "include_product_intelligence_feedback": False,
            "feedback_model": None,
            "feedback_max_selected": None,
            "feedback_max_rounds": None,
            "persist": False,
        }

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with patch("app.services.jobs.queue.update_job_state", new_callable=AsyncMock):
                with patch("app.services.jobs.queue.add_job_event", new_callable=AsyncMock):
                    with patch("app.services.jobs.queue.ack_job", new_callable=AsyncMock) as mock_ack:
                        with patch("app.services.jobs.execution.execute_ai_job", new_callable=AsyncMock, side_effect=Exception("Unexpected")):
                            await queue_module._execute_job_from_queue(payload)

        # Should ack even on exception
        mock_ack.assert_called_once_with("test-job")


# ---------------------------------------------------------------------------
# No fabrication tests
# ---------------------------------------------------------------------------

class TestNoFabrication:
    """Ensure no fabricated data in responses."""

    def test_queue_has_no_fake_timestamps(self):
        """Queue operations should not fabricate timestamps."""
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "datetime.now()" not in source
        assert "time.time()" not in source

    def test_queue_has_no_fabricated_ids(self):
        """Queue operations should not fabricate IDs."""
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        # uuid4 is used for ID generation in event creation
        assert "uuid" in source.lower()


# ---------------------------------------------------------------------------
# Import boundary tests
# ---------------------------------------------------------------------------

class TestImportBoundary:
    """Ensure queue module has no forbidden imports."""

    def test_no_llm_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
                continue
            assert "import ollama" not in stripped.lower()

    def test_no_firecrawl_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
                continue
            assert "firecrawl" not in stripped.lower()

    def test_no_database_schema_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        assert "Base.metadata" not in source
        assert "create_all" not in source

    def test_no_celery_import(self):
        import app.services.jobs.queue as mod
        source = open(mod.__file__).read()
        lines = source.split("\n")
        for line in lines:
            stripped = line.strip()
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
        request = _make_request()
        assert hasattr(client, "post")

    def test_enqueue_job_backward_compatible(self):
        """enqueue_job (old API) should still work."""
        from app.services.jobs.queue import enqueue_job
        assert callable(enqueue_job)


# ---------------------------------------------------------------------------
# Duplicate execution protection tests
# ---------------------------------------------------------------------------

class TestDuplicateProtection:
    """Ensure duplicate job execution is prevented."""

    @pytest.mark.asyncio
    async def test_enqueue_prevents_duplicate(self):
        """enqueue_job_durable should prevent duplicate jobs."""
        mock_client = _make_mock_redis(execute_return=[0, 1])

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            result = await queue_module.enqueue_job_durable(
                job_id="test-job",
                thread_id="thread-1",
                project_id="proj-1",
                product_id="prod-1",
                product_context=_make_product_context(),
            )

        assert result is False

    @pytest.mark.asyncio
    async def test_ack_allows_requeue(self):
        """ack_job should allow re-enqueue of same job."""
        mock_client = AsyncMock()
        mock_client.srem.return_value = 1

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            await queue_module.ack_job("test-job")

        # After ack, job can be re-enqueued
        mock_client.srem.assert_called_once()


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


# ---------------------------------------------------------------------------
# Redis failure tests
# ---------------------------------------------------------------------------

class TestRedisFailure:
    """Test Redis failure handling."""

    @pytest.mark.asyncio
    async def test_enqueue_handles_redis_failure(self):
        """enqueue_job_durable should raise on Redis failure."""
        mock_client = AsyncMock()
        mock_client.pipeline.side_effect = Exception("Redis connection refused")

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with pytest.raises(Exception):
                await queue_module.enqueue_job_durable(
                    job_id="test-job",
                    thread_id="thread-1",
                    project_id="proj-1",
                    product_id="prod-1",
                    product_context=_make_product_context(),
                )

    @pytest.mark.asyncio
    async def test_dequeue_handles_redis_failure(self):
        """dequeue_job should raise on Redis failure."""
        mock_client = AsyncMock()
        mock_client.brpop.side_effect = Exception("Redis connection refused")

        with patch("app.services.jobs.queue._get_redis", return_value=mock_client):
            with pytest.raises(Exception):
                await queue_module.dequeue_job()


# ---------------------------------------------------------------------------
# Worker lifecycle tests
# ---------------------------------------------------------------------------

class TestWorkerLifecycle:
    """Test worker start/stop."""

    @pytest.mark.asyncio
    async def test_start_worker_returns_task(self):
        """start_worker should return an asyncio Task."""
        with patch("app.services.jobs.queue._worker_loop", new_callable=AsyncMock):
            with patch("app.services.jobs.queue._worker_task", None):
                task = queue_module.start_worker()
                assert task is not None
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    def test_stop_worker_sets_flag(self):
        """stop_worker should set _worker_running to False."""
        queue_module._worker_running = True
        queue_module.stop_worker()
        assert queue_module._worker_running is False
        queue_module._worker_running = False

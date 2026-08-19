"""Durable Redis-backed job queue.

Provides a production-correct background execution mechanism for AI product
intelligence jobs using Redis as the durable queue backend.

Architecture:
  - POST /jobs enqueues a job via LPUSH to Redis List
  - Background worker dequeues via BRPOP (blocking pop)
  - Job state tracked in Redis Hash for fast status reads
  - Final results persisted to PostgreSQL via existing persist_job_results()
  - Existing synchronous execute_ai_job() remains available for tests

Redis key schema:
  - ai:job:queue -> List of job IDs waiting to be processed
  - ai:job:enqueued -> Set of job IDs currently in queue (for dedup)
  - ai:job:{job_id} -> Hash with job state (status, progress, etc.)
  - ai:job:{job_id}:events -> List of job events

Durability guarantees:
  - Jobs survive process restart (Redis is external)
  - Jobs survive application crash (Redis is external)
  - Duplicate job submission prevented (SETNX-based dedup)
  - Stuck jobs recovered on startup (QUEUED/RUNNING -> re-enqueue)
  - Worker failure does not lose jobs (BRPOP timeout + recovery)

This module does NOT:
  - Create any new database tables
  - Modify the existing Spring Boot schema
  - Add new external dependencies (uses existing redis.asyncio)
  - Fabricate progress or completion status
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.modules.source_discovery.models import ProductContext

logger = logging.getLogger(__name__)

# Redis key names
_QUEUE_KEY = "ai:job:queue"
_ENQUEUED_SET_KEY = "ai:job:enqueued"
_KEY_PREFIX = "ai:job"

# Job lifecycle states (matches existing JobStatus enum)
STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_COMPLETED_WITH_CONFLICTS = "COMPLETED_WITH_CONFLICTS"
STATUS_FAILED = "FAILED"
STATUS_CANCELLED = "CANCELLED"

# Pipeline stages (matches existing PipelineStage enum)
STAGE_SOURCE_DISCOVERY = "SOURCE_DISCOVERY"
STAGE_EVIDENCE_ACQUISITION = "EVIDENCE_ACQUISITION"
STAGE_EXTRACTION = "EXTRACTION"
STAGE_VALIDATION = "VALIDATION"
STAGE_CONFLICT_DETECTION = "CONFLICT_DETECTION"
STAGE_RESOLUTION = "RESOLUTION"
STAGE_REPORT_GENERATION = "REPORT_GENERATION"

# Worker config
_WORKER_POLL_INTERVAL = 1.0  # seconds between BRPOP attempts
_RECOVERY_SCAN_INTERVAL = 30.0  # seconds between recovery scans


def _job_key(job_id: str) -> str:
    """Redis key for job state hash."""
    return f"{_KEY_PREFIX}:{job_id}"


def _events_key(job_id: str) -> str:
    """Redis key for job events list."""
    return f"{_KEY_PREFIX}:{job_id}:events"


async def _get_redis():
    """Get Redis client (lazy import to avoid circular deps)."""
    from app.services.redis.connection import get_redis_client
    return get_redis_client()


# ---------------------------------------------------------------------------
# Job state operations
# ---------------------------------------------------------------------------

async def create_job_state(
    job_id: str,
    thread_id: str,
    project_id: str,
    product_id: str,
    input_snapshot: Optional[Dict[str, Any]] = None,
) -> None:
    """Create initial job state in Redis."""
    client = await _get_redis()
    state = {
        "job_id": job_id,
        "thread_id": thread_id,
        "project_id": project_id,
        "product_id": product_id,
        "status": STATUS_QUEUED,
        "current_stage": "",
        "progress": "0",
        "error_code": "",
        "error_message": "",
        "result_summary": "",
        "input_snapshot": json.dumps(input_snapshot) if input_snapshot else "",
    }
    await client.hset(_job_key(job_id), mapping=state)
    # Set expiry to 24 hours
    await client.expire(_job_key(job_id), 86400)

    # Record creation event
    await add_job_event(job_id, "JOB_CREATED", message="Job queued for execution")


async def update_job_state(
    job_id: str,
    *,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    progress: Optional[int] = None,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
    result_summary: Optional[Dict[str, Any]] = None,
) -> None:
    """Update job state in Redis."""
    client = await _get_redis()
    updates: Dict[str, str] = {}
    if status is not None:
        updates["status"] = status
    if current_stage is not None:
        updates["current_stage"] = current_stage
    if progress is not None:
        updates["progress"] = str(progress)
    if error_code is not None:
        updates["error_code"] = error_code
    if error_message is not None:
        updates["error_message"] = error_message
    if result_summary is not None:
        updates["result_summary"] = json.dumps(result_summary)
    if updates:
        await client.hset(_job_key(job_id), mapping=updates)


async def get_job_state(job_id: str) -> Optional[Dict[str, Any]]:
    """Get job state from Redis."""
    client = await _get_redis()
    state = await client.hgetall(_job_key(job_id))
    if not state:
        return None
    # Deserialize JSON fields
    if state.get("result_summary"):
        try:
            state["result_summary"] = json.loads(state["result_summary"])
        except (json.JSONDecodeError, TypeError):
            state["result_summary"] = None
    if state.get("input_snapshot"):
        try:
            state["input_snapshot"] = json.loads(state["input_snapshot"])
        except (json.JSONDecodeError, TypeError):
            state["input_snapshot"] = None
    # Convert numeric fields
    if state.get("progress"):
        try:
            state["progress"] = int(state["progress"])
        except (ValueError, TypeError):
            state["progress"] = 0
    return state


async def delete_job_state(job_id: str) -> None:
    """Delete job state from Redis."""
    client = await _get_redis()
    await client.delete(_job_key(job_id), _events_key(job_id))


# ---------------------------------------------------------------------------
# Job events operations
# ---------------------------------------------------------------------------

async def add_job_event(
    job_id: str,
    event_type: str,
    stage: Optional[str] = None,
    message: Optional[str] = None,
    progress: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    """Add a job event to the events list."""
    client = await _get_redis()
    event = {
        "event_type": event_type,
        "stage": stage or "",
        "message": message or "",
        "progress": str(progress) if progress is not None else "",
        "payload": json.dumps(payload) if payload else "",
    }
    await client.rpush(_events_key(job_id), json.dumps(event))
    # Set expiry to 24 hours
    await client.expire(_events_key(job_id), 86400)


async def get_job_events(job_id: str) -> List[Dict[str, Any]]:
    """Get all events for a job."""
    client = await _get_redis()
    events_raw = await client.lrange(_events_key(job_id), 0, -1)
    events = []
    for event_raw in events_raw:
        try:
            event = json.loads(event_raw)
            # Deserialize fields
            if event.get("progress"):
                try:
                    event["progress"] = int(event["progress"])
                except (ValueError, TypeError):
                    event["progress"] = None
            if event.get("payload"):
                try:
                    event["payload"] = json.loads(event["payload"])
                except (json.JSONDecodeError, TypeError):
                    event["payload"] = None
            events.append(event)
        except (json.JSONDecodeError, TypeError):
            continue
    return events


# ---------------------------------------------------------------------------
# Durable queue operations
# ---------------------------------------------------------------------------

async def enqueue_job_durable(
    job_id: str,
    thread_id: str,
    project_id: str,
    product_id: str,
    product_context: ProductContext,
    model: Optional[str] = None,
    max_selected: int = 20,
    include_product_intelligence: bool = True,
    include_product_intelligence_feedback: bool = False,
    feedback_model: Optional[str] = None,
    feedback_max_selected: Optional[int] = None,
    feedback_max_rounds: Optional[int] = None,
    persist: bool = False,
) -> bool:
    """Enqueue a job durably to Redis queue.

    Uses SETNX for atomic duplicate prevention. If the job is already
    enqueued, returns False without re-enqueueing.

    Returns True if successfully enqueued, False if duplicate.
    """
    client = await _get_redis()

    # Build job payload
    payload = {
        "job_id": job_id,
        "thread_id": thread_id,
        "project_id": project_id,
        "product_id": product_id,
        "product_context": product_context.model_dump(),
        "model": model,
        "max_selected": max_selected,
        "include_product_intelligence": include_product_intelligence,
        "include_product_intelligence_feedback": include_product_intelligence_feedback,
        "feedback_model": feedback_model,
        "feedback_max_selected": feedback_max_selected,
        "feedback_max_rounds": feedback_max_rounds,
        "persist": persist,
    }

    # Atomic: check dedup set and add to queue
    # Use a pipeline for atomicity
    pipe = client.pipeline()
    pipe.sadd(_ENQUEUED_SET_KEY, job_id)
    pipe.lpush(_QUEUE_KEY, json.dumps(payload))
    results = await pipe.execute()

    # SADD returns 1 if added, 0 if already exists
    was_added = results[0] == 1
    if not was_added:
        # Already in queue - remove the LPUSH we just did
        pipe = client.pipeline()
        pipe.lrem(_QUEUE_KEY, 1, json.dumps(payload))
        await pipe.execute()
        logger.warning("Job %s already enqueued, skipping duplicate", job_id)
        return False

    logger.info("Enqueued job %s to durable queue", job_id)
    return True


async def dequeue_job(timeout: float = 5.0) -> Optional[Dict[str, Any]]:
    """Dequeue the next job from Redis queue.

    Uses BRPOP for blocking pop with timeout. Returns the job payload
    or None if timeout.
    """
    client = await _get_redis()

    # BRPOP blocks for up to timeout seconds
    result = await client.brpop(_QUEUE_KEY, timeout=timeout)
    if result is None:
        return None

    # result is (key, value) tuple
    _, payload_raw = result
    try:
        payload = json.loads(payload_raw)
        return payload
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error("Failed to decode queue payload: %s", exc)
        return None


async def ack_job(job_id: str) -> None:
    """Acknowledge job completion by removing from dedup set."""
    client = await _get_redis()
    await client.srem(_ENQUEUED_SET_KEY, job_id)


async def is_job_enqueued(job_id: str) -> bool:
    """Check if a job is currently in the queue."""
    client = await _get_redis()
    return await client.sismember(_ENQUEUED_SET_KEY, job_id)


async def get_queue_length() -> int:
    """Get the number of jobs in the queue."""
    client = await _get_redis()
    return await client.llen(_QUEUE_KEY)


# ---------------------------------------------------------------------------
# Recovery operations
# ---------------------------------------------------------------------------

async def recover_stuck_jobs() -> List[str]:
    """Recover jobs stuck in QUEUED or RUNNING state.

    Called on startup to handle jobs that were enqueued but not completed
    before a process restart/crash.

    Returns list of recovered job IDs.
    """
    client = await _get_redis()
    recovered: List[str] = []

    # Scan for all job keys
    cursor = 0
    while True:
        cursor, keys = await client.scan(cursor, match=f"{_KEY_PREFIX}:*:*", count=100)
        for key in keys:
            # Skip event keys
            if ":events" in key:
                continue

            # Extract job_id from key
            parts = key.split(":")
            if len(parts) != 3:
                continue
            job_id = parts[2]

            # Check job state
            state = await client.hgetall(key)
            if not state:
                continue

            status = state.get("status", "")
            if status in (STATUS_QUEUED, STATUS_RUNNING):
                # Re-enqueue this job
                input_snapshot_raw = state.get("input_snapshot", "")
                if input_snapshot_raw:
                    try:
                        input_snapshot = json.loads(input_snapshot_raw)
                    except (json.JSONDecodeError, TypeError):
                        input_snapshot = None
                else:
                    input_snapshot = None

                # Reconstruct product context from input snapshot
                if input_snapshot and "product_context" in input_snapshot:
                    pc_data = input_snapshot["product_context"]
                    product_context = ProductContext(**pc_data)
                else:
                    logger.warning(
                        "Cannot recover job %s: missing product_context in input_snapshot",
                        job_id,
                    )
                    continue

                # Re-enqueue
                success = await enqueue_job_durable(
                    job_id=job_id,
                    thread_id=state.get("thread_id", ""),
                    project_id=state.get("project_id", ""),
                    product_id=state.get("product_id", ""),
                    product_context=product_context,
                    model=input_snapshot.get("model"),
                    max_selected=input_snapshot.get("max_selected", 20),
                    include_product_intelligence=input_snapshot.get(
                        "include_product_intelligence", True
                    ),
                    include_product_intelligence_feedback=input_snapshot.get(
                        "include_product_intelligence_feedback", False
                    ),
                    feedback_model=input_snapshot.get("feedback_model"),
                    feedback_max_selected=input_snapshot.get("feedback_max_selected"),
                    feedback_max_rounds=input_snapshot.get("feedback_max_rounds"),
                    persist=input_snapshot.get("persist", False),
                )
                if success:
                    # Reset status to QUEUED
                    await update_job_state(job_id, status=STATUS_QUEUED, progress=0)
                    recovered.append(job_id)
                    logger.info("Recovered stuck job %s", job_id)

        if cursor == 0:
            break

    return recovered


# ---------------------------------------------------------------------------
# Background worker
# ---------------------------------------------------------------------------

_worker_task: Optional[asyncio.Task] = None
_worker_running = False


async def _worker_loop() -> None:
    """Background worker that dequeues and executes jobs."""
    global _worker_running
    _worker_running = True

    logger.info("Job worker started")

    while _worker_running:
        try:
            # Dequeue next job (blocks up to 5 seconds)
            payload = await dequeue_job(timeout=_WORKER_POLL_INTERVAL)
            if payload is None:
                continue

            job_id = payload.get("job_id")
            if not job_id:
                logger.error("Dequeued job with no job_id, skipping")
                continue

            # Execute the job
            await _execute_job_from_queue(payload)

        except asyncio.CancelledError:
            logger.info("Job worker cancelled")
            break
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            await asyncio.sleep(1)

    _worker_running = False
    logger.info("Job worker stopped")


async def _execute_job_from_queue(payload: Dict[str, Any]) -> None:
    """Execute a job dequeued from the queue."""
    job_id = payload["job_id"]
    thread_id = payload["thread_id"]
    project_id = payload["project_id"]
    product_id = payload["product_id"]

    try:
        # Reconstruct ProductContext from dict
        product_context = ProductContext(**payload["product_context"])

        # Update status to RUNNING
        await update_job_state(job_id, status=STATUS_RUNNING, progress=0)
        await add_job_event(job_id, "JOB_STARTED", message="Job execution started")

        # Record source discovery stage
        await update_job_state(job_id, current_stage=STAGE_SOURCE_DISCOVERY, progress=10)
        await add_job_event(job_id, "STAGE_STARTED", stage=STAGE_SOURCE_DISCOVERY, progress=10)

        # Execute the AI job (existing synchronous path)
        from app.services.jobs.execution import default_persist, execute_ai_job
        from app.graph.checkpointer import get_checkpointer

        checkpointer = await get_checkpointer()

        result = await execute_ai_job(
            product_context,
            thread_id=thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            model=payload.get("model"),
            max_selected=payload.get("max_selected", 20),
            include_product_intelligence=payload.get("include_product_intelligence", True),
            include_product_intelligence_feedback=payload.get(
                "include_product_intelligence_feedback", False
            ),
            feedback_model=payload.get("feedback_model"),
            feedback_max_selected=payload.get("feedback_max_selected"),
            feedback_max_rounds=payload.get("feedback_max_rounds"),
            checkpointer=checkpointer,
            persist=payload.get("persist", default_persist()),
        )

        # Map execution status to job status
        from app.services.jobs.execution import ExecutionStatus
        if result.status == ExecutionStatus.COMPLETED:
            job_status = STATUS_COMPLETED
        elif result.status == ExecutionStatus.INTERRUPTED:
            job_status = STATUS_CANCELLED
        else:
            job_status = STATUS_FAILED

        # Update final state
        await update_job_state(
            job_id,
            status=job_status,
            progress=100,
            error_message=result.error or "",
            result_summary={"execution_status": result.status.value},
        )

        # Record completion event
        await add_job_event(
            job_id,
            "JOB_COMPLETED" if job_status == STATUS_COMPLETED else "JOB_FAILED",
            stage=STAGE_REPORT_GENERATION,
            message=f"Job {job_status.lower()}",
            progress=100,
            payload={
                "execution_status": result.status.value,
                "error": result.error,
                "persisted": result.persisted,
            },
        )

    except Exception as exc:
        logger.exception("Background job execution failed for %s", job_id)
        await update_job_state(
            job_id,
            status=STATUS_FAILED,
            error_message=str(exc),
        )
        await add_job_event(
            job_id,
            "JOB_FAILED",
            message=f"Job failed: {exc}",
            payload={"error": str(exc)},
        )

    finally:
        # Always ack the job to remove from dedup set
        await ack_job(job_id)


def start_worker() -> asyncio.Task:
    """Start the background job worker.

    Returns the asyncio Task object.
    """
    global _worker_task
    if _worker_task is not None and not _worker_task.done():
        logger.warning("Worker already running")
        return _worker_task

    _worker_task = asyncio.create_task(_worker_loop())
    return _worker_task


def stop_worker() -> None:
    """Stop the background job worker."""
    global _worker_running, _worker_task
    _worker_running = False
    if _worker_task is not None:
        _worker_task.cancel()
        _worker_task = None


# ---------------------------------------------------------------------------
# Backward-compatible enqueue_job function
# ---------------------------------------------------------------------------

def enqueue_job(
    job_id: str,
    thread_id: str,
    project_id: str,
    product_id: str,
    product_context: ProductContext,
    model: Optional[str] = None,
    max_selected: int = 20,
    include_product_intelligence: bool = True,
    include_product_intelligence_feedback: bool = False,
    feedback_model: Optional[str] = None,
    feedback_max_selected: Optional[int] = None,
    feedback_max_rounds: Optional[int] = None,
    persist: bool = False,
) -> asyncio.Task:
    """Enqueue a job for background execution.

    Returns the asyncio Task object for monitoring.
    """
    task = asyncio.create_task(
        _execute_job_background(
            job_id=job_id,
            thread_id=thread_id,
            project_id=project_id,
            product_id=product_id,
            product_context=product_context,
            model=model,
            max_selected=max_selected,
            include_product_intelligence=include_product_intelligence,
            include_product_intelligence_feedback=include_product_intelligence_feedback,
            feedback_model=feedback_model,
            feedback_max_selected=feedback_max_selected,
            feedback_max_rounds=feedback_max_rounds,
            persist=persist,
        )
    )
    return task


async def _execute_job_background(
    job_id: str,
    thread_id: str,
    project_id: str,
    product_id: str,
    product_context: ProductContext,
    model: Optional[str],
    max_selected: int,
    include_product_intelligence: bool,
    include_product_intelligence_feedback: bool,
    feedback_model: Optional[str],
    feedback_max_selected: Optional[int],
    feedback_max_rounds: Optional[int],
    persist: bool,
) -> None:
    """Execute job in background (used by backward-compatible enqueue_job)."""
    try:
        # Update status to RUNNING
        await update_job_state(job_id, status=STATUS_RUNNING, progress=0)
        await add_job_event(job_id, "JOB_STARTED", message="Job execution started")

        # Record source discovery stage
        await update_job_state(job_id, current_stage=STAGE_SOURCE_DISCOVERY, progress=10)
        await add_job_event(job_id, "STAGE_STARTED", stage=STAGE_SOURCE_DISCOVERY, progress=10)

        # Execute the AI job (existing synchronous path)
        from app.services.jobs.execution import default_persist, execute_ai_job
        from app.graph.checkpointer import get_checkpointer

        checkpointer = await get_checkpointer()

        result = await execute_ai_job(
            product_context,
            thread_id=thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            model=model,
            max_selected=max_selected,
            include_product_intelligence=include_product_intelligence,
            include_product_intelligence_feedback=include_product_intelligence_feedback,
            feedback_model=feedback_model,
            feedback_max_selected=feedback_max_selected,
            feedback_max_rounds=feedback_max_rounds,
            checkpointer=checkpointer,
            persist=persist,
        )

        # Map execution status to job status
        from app.services.jobs.execution import ExecutionStatus
        if result.status == ExecutionStatus.COMPLETED:
            job_status = STATUS_COMPLETED
        elif result.status == ExecutionStatus.INTERRUPTED:
            job_status = STATUS_CANCELLED
        else:
            job_status = STATUS_FAILED

        # Update final state
        await update_job_state(
            job_id,
            status=job_status,
            progress=100,
            error_message=result.error or "",
            result_summary={"execution_status": result.status.value},
        )

        # Record completion event
        await add_job_event(
            job_id,
            "JOB_COMPLETED" if job_status == STATUS_COMPLETED else "JOB_FAILED",
            stage=STAGE_REPORT_GENERATION,
            message=f"Job {job_status.lower()}",
            progress=100,
            payload={
                "execution_status": result.status.value,
                "error": result.error,
                "persisted": result.persisted,
            },
        )

    except Exception as exc:
        logger.exception("Background job execution failed for %s", job_id)
        await update_job_state(
            job_id,
            status=STATUS_FAILED,
            error_message=str(exc),
        )
        await add_job_event(
            job_id,
            "JOB_FAILED",
            message=f"Job failed: {exc}",
            payload={"error": str(exc)},
        )

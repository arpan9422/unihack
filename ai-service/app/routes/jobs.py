"""Job submission and status REST API routes.

Exposes the AI product intelligence pipeline via HTTP endpoints with
asynchronous job lifecycle management.

Endpoints:
  POST /jobs          - Submit job (returns immediately)
  GET /jobs/{job_id}  - Get job status
  GET /jobs/{job_id}/events - Get job events
"""
import json
import logging
import uuid
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.db.database import get_session_factory
from app.modules.product_intelligence.canonical_report import ProductIntelligenceResponse
from app.modules.product_intelligence.pim_exporter import export_to_pim_format
from app.modules.source_discovery.models import ProductContext
from app.schemas.job_submission import (
    JobEventResponse,
    JobEventsResponse,
    JobExecutionResponse,
    JobStatusResponse,
    JobSubmittedResponse,
    JobSubmissionRequest,
)
from app.services.jobs.execution import execute_ai_job
from app.services.jobs.queue import (
    add_job_event,
    create_job_state,
    enqueue_job_durable,
    get_job_events,
    get_job_state,
    recover_stuck_jobs,
)
from app.services.storage.service import create_storage_service_from_env

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _build_product_context(request: JobSubmissionRequest) -> ProductContext:
    """Convert API request to internal ProductContext model."""
    pc = request.product_context
    return ProductContext(
        product_name=pc.product_name,
        brand=pc.brand,
        manufacturer=pc.manufacturer,
        model_number=pc.model_number,
        category=pc.category,
        description=pc.description,
        sku=pc.sku,
        upc=pc.upc,
        ean=pc.ean,
        gtin=pc.gtin,
        extra=pc.extra,
    )


@router.post("", response_model=JobSubmittedResponse)
async def submit_job(request: JobSubmissionRequest) -> JobSubmittedResponse:
    """Submit an AI product intelligence job for async execution.

    Accepts product context and configuration, queues the job for
    background execution, and returns immediately with job identifiers.
    """
    thread_id = request.thread_id or str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    product_id = str(request.product_id)
    project_id = str(request.project_id)

    product_context = _build_product_context(request)

    # Create initial job state in Redis
    input_snapshot = {
        "product_context": request.product_context.model_dump(),
        "model": request.model,
        "max_selected": request.max_selected,
        "include_product_intelligence": request.include_product_intelligence,
        "include_product_intelligence_feedback": request.include_product_intelligence_feedback,
        "feedback_model": request.feedback_model,
        "feedback_max_selected": request.feedback_max_selected,
        "feedback_max_rounds": request.feedback_max_rounds,
        "persist": request.persist,
    }

    try:
        await create_job_state(
            job_id=job_id,
            thread_id=thread_id,
            project_id=project_id,
            product_id=product_id,
            input_snapshot=input_snapshot,
        )
    except Exception as exc:
        logger.exception("Failed to create job state for %s", job_id)
        raise HTTPException(status_code=500, detail=f"Failed to create job: {exc}")

    # Enqueue to durable Redis queue
    try:
        enqueued = await enqueue_job_durable(
            job_id=job_id,
            thread_id=thread_id,
            project_id=project_id,
            product_id=product_id,
            product_context=product_context,
            model=request.model,
            max_selected=request.max_selected,
            include_product_intelligence=request.include_product_intelligence,
            include_product_intelligence_feedback=request.include_product_intelligence_feedback,
            feedback_model=request.feedback_model,
            feedback_max_selected=request.feedback_max_selected,
            feedback_max_rounds=request.feedback_max_rounds,
            persist=request.persist,
        )
        if not enqueued:
            raise HTTPException(
                status_code=409,
                detail=f"Job {job_id} is already enqueued",
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to enqueue job %s", job_id)
        raise HTTPException(status_code=500, detail=f"Failed to enqueue job: {exc}")

    return JobSubmittedResponse(
        job_id=job_id,
        thread_id=thread_id,
        project_id=project_id,
        product_id=product_id,
        status="QUEUED",
        message="Job queued for execution",
    )

@router.post("/{job_id}/retry", response_model=JobSubmittedResponse)
async def retry_job(job_id: str) -> JobSubmittedResponse:
    """Retry an existing job from where it left off."""
    state = await get_job_state(job_id)
    if not state:
        raise HTTPException(status_code=404, detail="Job not found")

    input_snapshot = state.get("input_snapshot", {})
    pc_data = input_snapshot.get("product_context", {})
    
    # Remove any extra fields from pc_data before passing to ProductContext
    valid_pc_fields = ProductContext.model_fields.keys()
    filtered_pc_data = {k: v for k, v in pc_data.items() if k in valid_pc_fields}

    # Enqueue to durable Redis queue using exact same thread_id
    try:
        enqueued = await enqueue_job_durable(
            job_id=job_id,
            thread_id=state["thread_id"],
            project_id=state["project_id"],
            product_id=state["product_id"],
            product_context=ProductContext(**filtered_pc_data),
            model=input_snapshot.get("model"),
            max_selected=input_snapshot.get("max_selected", 20),
            include_product_intelligence=input_snapshot.get("include_product_intelligence", True),
            include_product_intelligence_feedback=input_snapshot.get("include_product_intelligence_feedback", False),
            persist=input_snapshot.get("persist", True),
        )
        if not enqueued:
            raise HTTPException(
                status_code=409,
                detail=f"Job {job_id} is already enqueued",
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to enqueue retry job %s", job_id)
        raise HTTPException(status_code=500, detail=f"Failed to enqueue job: {exc}")

    return JobSubmittedResponse(
        job_id=job_id,
        thread_id=state["thread_id"],
        project_id=state["project_id"],
        product_id=state["product_id"],
        status="QUEUED",
        message="Job retry queued for execution",
    )


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str) -> JobStatusResponse:
    """Get current job status.

    Returns the current state of the job including status, progress,
    and any error information.
    """
    state = await get_job_state(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    # Handle empty strings from Redis as None
    result_summary = state.get("result_summary")
    if not result_summary or result_summary == "":
        result_summary = None
    input_snapshot = state.get("input_snapshot")
    if not input_snapshot or input_snapshot == "":
        input_snapshot = None

    return JobStatusResponse(
        job_id=state.get("job_id", job_id),
        thread_id=state.get("thread_id", ""),
        project_id=state.get("project_id", ""),
        product_id=state.get("product_id", ""),
        status=state.get("status", "UNKNOWN"),
        current_stage=state.get("current_stage") or None,
        progress=state.get("progress", 0),
        error_code=state.get("error_code") or None,
        error_message=state.get("error_message") or None,
        result_summary=result_summary,
        input_snapshot=input_snapshot,
    )


@router.get("/{job_id}/events", response_model=JobEventsResponse)
async def get_job_events_endpoint(job_id: str) -> JobEventsResponse:
    """Get all events for a job.

    Returns a chronological list of events tracking the job's
    lifecycle through the pipeline.
    """
    # Verify job exists
    state = await get_job_state(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    events = await get_job_events(job_id)
    return JobEventsResponse(
        job_id=job_id,
        events=[
            JobEventResponse(
                event_type=e.get("event_type", ""),
                stage=e.get("stage") or None,
                message=e.get("message") or None,
                progress=e.get("progress") if e.get("progress") not in (None, "") else None,
                payload=e.get("payload") if e.get("payload") not in (None, "") else None,
            )
            for e in events
        ],
    )



@router.get(
    "/{job_id}/result",
    response_model=ProductIntelligenceResponse,
    summary="Get Job Result",
    description="Retrieve the canonical ProductIntelligenceResponse associated with a completed job.",
)
async def get_job_result(job_id: UUID) -> ProductIntelligenceResponse:
    """Retrieve canonical product intelligence result for a completed job.

    Prefers the persisted canonical report artifact.
    If the job does not exist, returns HTTP 404.
    If the job is not completed or failed, returns an appropriate 409 Conflict.
    """
    job_uuid_str = str(job_id)
    factory = get_session_factory()

    # Step 1: Check database job record
    job_uuid = UUID(str(job_id))
    job_row = None
    if factory is not None:
        async with factory() as session:
            query_job = text("SELECT id, product_id, project_id, status, error_message FROM jobs WHERE id = :job_id")
            job_row = (await session.execute(query_job, {"job_id": job_uuid})).mappings().first()

    # Step 2: If not in DB, fallback to Redis job state
    job_state = None
    if job_row is None:
        job_state = await get_job_state(job_uuid_str)

    if job_row is None and job_state is None:
        raise HTTPException(
            status_code=404,
            detail=f"Job {job_uuid_str} not found",
        )

    # Determine job status
    status = (job_row["status"] if job_row else job_state.get("status", "UNKNOWN")).upper()
    error_msg = job_row.get("error_message") if job_row else job_state.get("error_message")

    if status == "FAILED":
        detail_msg = f"Job {job_uuid_str} failed"
        if error_msg:
            detail_msg += f": {error_msg}"
        raise HTTPException(status_code=409, detail=detail_msg)

    if status != "COMPLETED":
        raise HTTPException(
            status_code=409,
            detail=f"Job {job_uuid_str} is not completed (current status: {status})",
        )

    # Step 3: Retrieve report from PostgreSQL / StorageService
    if factory is not None:
        async with factory() as session:
            query_report = text(
                """
                SELECT storage_path
                FROM reports
                WHERE job_id = :job_id AND CAST(status AS TEXT) = 'COMPLETED'
                ORDER BY created_at DESC
                LIMIT 1
                """
            )
            report_row = (await session.execute(query_report, {"job_id": job_uuid})).mappings().first()

            if report_row and report_row.get("storage_path"):
                storage_path = report_row["storage_path"]
                storage = create_storage_service_from_env()
                get_res = await storage.get(storage_path)
                if get_res.success and get_res.data:
                    try:
                        payload = json.loads(get_res.data.decode("utf-8"))
                        return ProductIntelligenceResponse.model_validate(payload)
                    except Exception as exc:
                        logger.warning("Failed to parse report artifact for job %s: %s", job_uuid_str, exc)

    # Step 4: Fallback to product's latest report if job_id was not directly linked in reports
    product_uuid = UUID(str(job_row["product_id"])) if job_row and job_row.get("product_id") else (UUID(str(job_state["product_id"])) if job_state and job_state.get("product_id") else None)
    if product_uuid and factory is not None:
        async with factory() as session:
            query_prod_report = text(
                """
                SELECT storage_path
                FROM reports
                WHERE product_id = :product_id AND CAST(status AS TEXT) = 'COMPLETED'
                ORDER BY created_at DESC
                LIMIT 1
                """
            )
            prod_report_row = (await session.execute(query_prod_report, {"product_id": product_uuid})).mappings().first()
            if prod_report_row and prod_report_row.get("storage_path"):
                storage_path = prod_report_row["storage_path"]
                storage = create_storage_service_from_env()
                get_res = await storage.get(storage_path)
                if get_res.success and get_res.data:
                    try:
                        payload = json.loads(get_res.data.decode("utf-8"))
                        return ProductIntelligenceResponse.model_validate(payload)
                    except Exception as exc:
                        logger.warning("Failed to parse product report artifact for job %s: %s", job_uuid_str, exc)

    raise HTTPException(
        status_code=404,
        detail=f"No completed product intelligence report artifact found for job {job_uuid_str}",
    )


@router.get(
    "/{job_id}/export/pim",
    summary="Export Job Result to PIM Format",
    description="Retrieve the product intelligence result flattened into a standard PIM column-oriented format.",
)
async def export_job_result_pim(job_id: UUID) -> dict:
    """Export the canonical product intelligence result as a flattened PIM schema.
    
    Internally fetches the completed job result and maps it to the
    hardcoded static and dynamic column format required for PIM ingestion.
    """
    canonical_result = await get_job_result(job_id)
    return export_to_pim_format(canonical_result)


# ---------------------------------------------------------------------------
# Synchronous execution endpoint (backward compatible for tests)
# ---------------------------------------------------------------------------

@router.post("/execute", response_model=JobExecutionResponse)
async def execute_job_sync(request: JobSubmissionRequest) -> JobExecutionResponse:
    """Execute a job synchronously (for testing/internal use).

    This endpoint blocks until the job completes. For production use,
    prefer POST /jobs which returns immediately.
    """
    thread_id = request.thread_id or str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    product_id = str(request.product_id)
    project_id = str(request.project_id)

    product_context = _build_product_context(request)

    try:
        from app.graph.checkpointer import get_checkpointer
        from app.services.jobs.execution import default_persist

        checkpointer = await get_checkpointer()
        result = await execute_ai_job(
            product_context,
            thread_id=thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            model=request.model,
            max_selected=request.max_selected,
            include_product_intelligence=request.include_product_intelligence,
            include_product_intelligence_feedback=request.include_product_intelligence_feedback,
            feedback_model=request.feedback_model,
            feedback_max_selected=request.feedback_max_selected,
            feedback_max_rounds=request.feedback_max_rounds,
            checkpointer=checkpointer,
            persist=request.persist or default_persist(),
        )
    except Exception as exc:
        logger.exception("Job execution failed")
        raise HTTPException(status_code=500, detail=str(exc))

    return JobExecutionResponse(
        status=result.status.value,
        thread_id=result.thread_id,
        job_id=result.job_id,
        project_id=result.project_id,
        product_id=result.product_id,
        error=result.error,
        persisted=result.persisted,
        persistence_error=result.persistence_error,
    )

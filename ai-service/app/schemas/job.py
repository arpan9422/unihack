from datetime import datetime
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from .base import BaseEntitySchema, BaseCreatedEntitySchema
from .enums import JobType, JobStatus, PipelineStage

class JobEventSchema(BaseCreatedEntitySchema):
    id: int # Long in Java, auto increment usually int
    job_id: UUID
    event_type: str
    stage: Optional[PipelineStage] = None
    progress: Optional[int] = None
    message: Optional[str] = None
    payload: Optional[Any] = None

class JobSchema(BaseEntitySchema):
    id: UUID
    product_id: UUID
    project_id: UUID
    job_type: JobType = JobType.FULL_ENRICHMENT
    status: JobStatus = JobStatus.QUEUED
    current_stage: Optional[PipelineStage] = None
    progress: int = 0
    input_snapshot: Optional[Any] = None
    result_summary: Optional[Any] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None

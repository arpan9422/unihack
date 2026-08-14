from datetime import datetime
from typing import Optional
from uuid import UUID
from .base import BaseEntitySchema, BaseCreatedEntitySchema
from .enums import ConflictType, ConflictStatus, ResolutionMethod, ExtractionMethod

class ConflictCandidateSchema(BaseCreatedEntitySchema):
    id: UUID
    conflict_id: UUID
    source_id: Optional[UUID] = None
    evidence_id: Optional[UUID] = None
    value_text: Optional[str] = None
    value_number: Optional[float] = None
    unit: Optional[str] = None
    confidence: Optional[float] = None
    source_url: Optional[str] = None
    snippet: Optional[str] = None
    extraction_method: Optional[ExtractionMethod] = None
    is_selected: bool = False

class ConflictSchema(BaseEntitySchema):
    id: UUID
    product_id: UUID
    attribute_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    attribute_name: str
    conflict_type: ConflictType = ConflictType.VALUE_MISMATCH
    status: ConflictStatus = ConflictStatus.OPEN
    resolved_value: Optional[str] = None
    resolution_method: Optional[ResolutionMethod] = None
    resolution_reason: Optional[str] = None
    resolved_by: Optional[UUID] = None
    resolved_at: Optional[datetime] = None

from typing import Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import ExtractionMethod

class AttributeEvidenceSchema(BaseEntitySchema):
    id: UUID
    attribute_id: UUID
    source_id: Optional[UUID] = None
    document_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    source_url: Optional[str] = None
    snippet: Optional[str] = None
    page_number: Optional[int] = None
    extraction_method: ExtractionMethod = ExtractionMethod.WEB_EXTRACTION
    confidence: Optional[float] = None

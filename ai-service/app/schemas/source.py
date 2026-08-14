from typing import Any, Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import SourceType

class SourceSchema(BaseEntitySchema):
    id: UUID
    product_id: UUID
    job_id: Optional[UUID] = None
    url: str
    source_type: SourceType
    title: Optional[str] = None
    domain_name: Optional[str] = None
    reliability_score: Optional[float] = None
    content_hash: Optional[str] = None
    metadata: Optional[Any] = None

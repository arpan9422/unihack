from typing import Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import DocumentType, DocumentStatus

class DocumentSchema(BaseEntitySchema):
    id: UUID
    product_id: UUID
    source_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    file_name: str
    document_type: DocumentType
    storage_path: Optional[str] = None
    status: DocumentStatus = DocumentStatus.DISCOVERED
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    content_hash: Optional[str] = None

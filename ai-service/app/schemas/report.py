from typing import Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import ReportType, ReportFormat, ReportStatus

class ReportSchema(BaseEntitySchema):
    id: UUID
    product_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    report_type: ReportType = ReportType.COMPLIANCE
    report_format: ReportFormat = ReportFormat.PDF
    status: ReportStatus = ReportStatus.PENDING
    storage_path: Optional[str] = None
    file_size: Optional[int] = None

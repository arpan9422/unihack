from __future__ import annotations

from typing import Optional
from uuid import UUID
from pydantic import Field

from app.modules.product_intelligence.canonical_report import ProductIntelligenceResponse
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


class ReportDetailResponse(ReportSchema):
    """Detailed report response containing metadata and canonical content if available."""

    content: Optional[ProductIntelligenceResponse] = Field(
        None,
        description="Canonical ProductIntelligenceResponse payload if report is completed and format is JSON",
    )

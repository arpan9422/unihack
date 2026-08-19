"""Report REST API routes.

Provides endpoints to retrieve persisted product intelligence reports and metadata.
"""
from __future__ import annotations

import json
import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.db.database import get_session_factory
from app.modules.product_intelligence.canonical_report import ProductIntelligenceResponse
from app.schemas.enums import ReportFormat, ReportStatus, ReportType
from app.schemas.report import ReportDetailResponse
from app.services.storage.service import create_storage_service_from_env

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get(
    "/{report_id}",
    response_model=ReportDetailResponse,
    summary="Get Report By ID",
    description="Retrieve persisted report metadata and canonical content for a given report_id.",
)
async def get_report_by_id(report_id: UUID) -> ReportDetailResponse:
    """Retrieve report metadata and canonical ProductIntelligenceResponse content.

    If report does not exist, returns HTTP 404.
    If report is not completed, returns metadata with content=None and actual status.
    """
    factory = get_session_factory()
    if factory is None:
        raise HTTPException(
            status_code=503,
            detail="Database connection is not configured",
        )

    report_uuid = UUID(str(report_id))

    async with factory() as session:
        query = text(
            """
            SELECT id, product_id, project_id, job_id, report_type, report_format,
                   status, storage_path, file_size, created_at, updated_at
            FROM reports
            WHERE id = :report_id
            """
        )
        row = (await session.execute(query, {"report_id": report_uuid})).mappings().first()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail=f"Report {report_uuid} not found",
            )

        content: Optional[ProductIntelligenceResponse] = None
        storage_path = row.get("storage_path")
        status_val = str(row.get("status") or "").upper()

        if status_val == "COMPLETED" and storage_path:
            storage = create_storage_service_from_env()
            get_res = await storage.get(storage_path)
            if get_res.success and get_res.data:
                try:
                    payload = json.loads(get_res.data.decode("utf-8"))
                    content = ProductIntelligenceResponse.model_validate(payload)
                except Exception as exc:
                    logger.warning("Failed to parse stored report JSON for report %s: %s", report_uuid, exc)

        return ReportDetailResponse(
            id=UUID(str(row["id"])),
            product_id=UUID(str(row["product_id"])) if row.get("product_id") else None,
            project_id=UUID(str(row["project_id"])) if row.get("project_id") else None,
            job_id=UUID(str(row["job_id"])) if row.get("job_id") else None,
            report_type=ReportType(str(row["report_type"])),
            report_format=ReportFormat(str(row["report_format"])),
            status=ReportStatus(str(row["status"])),
            storage_path=storage_path,
            file_size=row.get("file_size"),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            content=content,
        )

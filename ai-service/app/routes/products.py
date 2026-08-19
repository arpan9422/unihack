"""Product REST API routes.

Provides endpoints to retrieve canonical product intelligence and metadata.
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
from app.services.storage.service import create_storage_service_from_env

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/products", tags=["products"])


@router.get(
    "/{product_id}/intelligence",
    response_model=ProductIntelligenceResponse,
    summary="Get Canonical Product Intelligence",
    description="Retrieve the canonical ProductIntelligenceResponse (schema 0.1.0) for a given product.",
)
async def get_product_intelligence(product_id: UUID) -> ProductIntelligenceResponse:
    """Retrieve canonical product intelligence for a given product_id.

    Reads the persisted canonical report artifact from StorageService.
    If no intelligence exists for the product, returns HTTP 404.
    """
    factory = get_session_factory()
    if factory is None:
        raise HTTPException(
            status_code=503,
            detail="Database connection is not configured",
        )

    product_uuid = UUID(str(product_id))

    async with factory() as session:
        # Step 1: Check if a COMPLETED report exists for this product
        query_report = text(
            """
            SELECT id, product_id, project_id, job_id, report_type, report_format,
                   status, storage_path, file_size, created_at, updated_at
            FROM reports
            WHERE product_id = :product_id AND CAST(status AS TEXT) = 'COMPLETED'
            ORDER BY created_at DESC
            LIMIT 1
            """
        )
        report_row = (await session.execute(query_report, {"product_id": product_uuid})).mappings().first()

        if report_row and report_row.get("storage_path"):
            storage_path = report_row["storage_path"]
            storage = create_storage_service_from_env()
            get_res = await storage.get(storage_path)
            if get_res.success and get_res.data:
                try:
                    payload = json.loads(get_res.data.decode("utf-8"))
                    return ProductIntelligenceResponse.model_validate(payload)
                except Exception as exc:
                    logger.warning("Failed to parse stored report JSON for product %s: %s", product_uuid, exc)

        # Step 2: If no report artifact, check if product exists at all
        query_product = text("SELECT id, product_name, brand FROM products WHERE id = :product_id")
        prod_row = (await session.execute(query_product, {"product_id": product_uuid})).mappings().first()

        if prod_row is None:
            raise HTTPException(
                status_code=404,
                detail=f"Product {product_uuid} not found",
            )

        # Step 3: Product exists, but no completed intelligence artifact is available
        raise HTTPException(
            status_code=404,
            detail=f"No completed product intelligence report found for product {product_uuid}",
        )

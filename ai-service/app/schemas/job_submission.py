"""Job submission request and response schemas.

These schemas define the REST API contract for submitting AI product
intelligence jobs. They are decoupled from internal persistence models.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator


class ProductContextRequest(BaseModel):
    """Product information needed for source discovery and enrichment.

    Allows providing any useful subset of product identification fields.
    At least one product identification field must be supplied.
    """

    model_config = {"protected_namespaces": (), "extra": "allow"}

    product_name: Optional[str] = Field(None, description="Product name")
    brand: Optional[str] = Field(None, description="Brand or manufacturer name")
    manufacturer: Optional[str] = Field(None, description="Manufacturer name")
    model_number: Optional[str] = Field(None, description="Model or part number")
    category: Optional[str] = Field(None, description="Product category")
    description: Optional[str] = Field(None, description="Brief product description")
    sku: Optional[str] = Field(None, description="SKU or product identifier")
    upc: Optional[str] = Field(None, description="UPC barcode")
    ean: Optional[str] = Field(None, description="EAN barcode")
    gtin: Optional[str] = Field(None, description="GTIN barcode")
    extra: Dict[str, Any] = Field(default_factory=dict, description="Additional product metadata")

    @model_validator(mode="before")
    @classmethod
    def map_aliases_and_validate(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Map common dataset / import aliases into standard fields
        model_num = (
            data.get("model_number")
            or data.get("part_number")
            or data.get("Part_Number")
            or data.get("PART_NUMBER")
            or data.get("mfg_part_num")
            or data.get("Mfg_Part_Num")
            or data.get("MFG_PART_NUM")
            or data.get("mpn")
            or data.get("MPN")
            or data.get("manufacturer_part_number")
            or data.get("MANUFACTURER_PART_NUMBER")
            or data.get("alternate_part_number")
            or data.get("ALTERNATE_PART_NUMBER")
        )
        desc = (
            data.get("description")
            or data.get("part_description")
            or data.get("Part_Description")
            or data.get("part_desc")
            or data.get("Part_Desc")
            or data.get("PART_DESC")
            or data.get("short_description")
            or data.get("SHORT_DESC")
            or data.get("long_description")
            or data.get("LONG_DESC1")
            or data.get("MOBILE_DESC")
            or data.get("INVOICE_DESC")
        )
        manuf = (
            data.get("manufacturer")
            or data.get("part_manuf")
            or data.get("Part_Manuf")
            or data.get("PART_MANUF")
            or data.get("manufacturer_name")
            or data.get("MANUFACTURER_NAME")
        )
        brand = (
            data.get("brand")
            or data.get("brand_name")
            or data.get("BRAND_NAME")
            or data.get("trade_name")
            or data.get("TRADE_NAME")
            or data.get("e1_brand")
            or data.get("E1_Brand")
            or data.get("unilog_brand")
            or data.get("Unilog_Brand")
            or data.get("dib_brand")
            or data.get("DIB_Brand")
        )
        sku = (
            data.get("sku")
            or data.get("sku_or_id")
            or data.get("sku_my_part_number")
            or data.get("SKU - MY_PART_NUMBER")
            or data.get("my_part_number")
        )
        upc = data.get("upc") or data.get("UPC")
        ean = data.get("ean") or data.get("EAN")
        gtin = data.get("gtin") or data.get("GTIN")
        prod_name = data.get("product_name") or data.get("Product_Name") or data.get("product_title")
        category = data.get("category") or data.get("Category")

        if model_num is not None and not data.get("model_number"):
            data["model_number"] = model_num
        if desc is not None and not data.get("description"):
            data["description"] = desc
        if manuf is not None and not data.get("manufacturer"):
            data["manufacturer"] = manuf
        if brand is not None and not data.get("brand"):
            data["brand"] = brand
        if sku is not None and not data.get("sku"):
            data["sku"] = sku
        if upc is not None and not data.get("upc"):
            data["upc"] = upc
        if ean is not None and not data.get("ean"):
            data["ean"] = ean
        if gtin is not None and not data.get("gtin"):
            data["gtin"] = gtin
        if prod_name is not None and not data.get("product_name"):
            data["product_name"] = prod_name
        if category is not None and not data.get("category"):
            data["category"] = category

        # Validate that at least one identifying field is present and non-empty
        identifying_values = [
            data.get("product_name"),
            data.get("brand"),
            data.get("manufacturer"),
            data.get("model_number"),
            data.get("category"),
            data.get("description"),
            data.get("sku"),
            data.get("upc"),
            data.get("ean"),
            data.get("gtin"),
        ]
        has_identifying_field = any(
            v is not None and str(v).strip() != "" for v in identifying_values
        )
        has_extra = bool(data.get("extra"))

        if not has_identifying_field and not has_extra:
            raise ValueError("At least one product identification field is required.")

        return data


class JobSubmissionRequest(BaseModel):
    """Request body for submitting an AI product intelligence job.

    Contains the product context and optional configuration for
    the AI pipeline execution.
    """

    product_context: ProductContextRequest = Field(..., description="Product information to analyze")
    project_id: UUID = Field(..., description="Project identifier")
    product_id: UUID = Field(..., description="Product identifier")
    thread_id: Optional[str] = Field(None, description="LangGraph thread ID (auto-generated if not provided)")
    model: Optional[str] = Field(None, description="LLM model override for PI pipeline")
    max_selected: int = Field(20, description="Maximum sources to select")
    include_product_intelligence: bool = Field(True, description="Whether to include PI node")
    include_product_intelligence_feedback: bool = Field(False, description="Whether to include PI Feedback node")
    feedback_model: Optional[str] = Field(None, description="LLM model override for feedback loop")
    feedback_max_selected: Optional[int] = Field(None, description="Source limit for feedback loop")
    feedback_max_rounds: Optional[int] = Field(None, description="Max rounds for feedback loop")
    persist: bool = Field(False, description="Whether to persist results to PostgreSQL")


class JobSubmittedResponse(BaseModel):
    """Response from successful job submission.

    Returns immediately without waiting for pipeline execution.
    """

    job_id: str = Field(..., description="Unique job identifier")
    thread_id: str = Field(..., description="Graph thread identifier")
    project_id: str = Field(..., description="Project identifier")
    product_id: str = Field(..., description="Product identifier")
    status: str = Field("QUEUED", description="Initial job status")
    message: str = Field("Job queued for execution", description="Status message")


class JobStatusResponse(BaseModel):
    """Response for job status check.

    Returns full state snapshot including current stage and progress.
    """

    job_id: str = Field(..., description="Job identifier")
    thread_id: str = Field(..., description="Graph thread identifier")
    project_id: str = Field(..., description="Project identifier")
    product_id: str = Field(..., description="Product identifier")
    status: str = Field(..., description="Current job status: QUEUED, IN_PROGRESS, COMPLETED, FAILED")
    current_stage: Optional[str] = Field(None, description="Current pipeline stage")
    progress: int = Field(0, ge=0, le=100, description="Progress percentage")
    error_code: Optional[str] = Field(None, description="Machine-readable error code if failed")
    error_message: Optional[str] = Field(None, description="Human-readable error message if failed")
    result_summary: Optional[Dict[str, Any]] = Field(None, description="Summary of extraction results if completed")
    input_snapshot: Optional[Dict[str, Any]] = Field(None, description="Input parameters used for the job")


class JobEventResponse(BaseModel):
    """Individual lifecycle event in a job's timeline."""

    event_type: str = Field(..., description="Event type name")
    stage: Optional[str] = Field(None, description="Pipeline stage")
    message: Optional[str] = Field(None, description="Human-readable event message")
    progress: Optional[int] = Field(None, description="Progress percentage at event time")
    payload: Optional[Dict[str, Any]] = Field(None, description="Stage-specific event payload")


class JobEventsResponse(BaseModel):
    """Response containing all events for a job."""

    job_id: str = Field(..., description="Job identifier")
    events: List[JobEventResponse] = Field(default_factory=list, description="Timeline of job events")


class JobExecutionResponse(BaseModel):
    """Response from synchronous job execution."""

    status: str = Field(..., description="Final execution status")
    thread_id: str = Field(..., description="Thread identifier")
    job_id: Optional[str] = Field(None, description="Job identifier")
    project_id: Optional[str] = Field(None, description="Project identifier")
    product_id: Optional[str] = Field(None, description="Product identifier")
    error: Optional[str] = Field(None, description="Error message if failed")
    persisted: bool = Field(False, description="Whether results were persisted to PostgreSQL")
    persistence_error: Optional[str] = Field(None, description="Persistence error message if persistence failed")

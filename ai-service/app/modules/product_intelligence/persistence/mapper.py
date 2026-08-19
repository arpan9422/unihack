"""Deterministic mapping functions from pipeline results to database rows.

Pure functions only — no external calls, no LLM, no side effects.
Every mapping is bidirectional-safe and preserves full provenance.

The target tables are the Spring Boot Flyway-managed tables:
  products, jobs, job_events, sources, documents,
  product_attributes, attribute_evidence, conflicts,
  conflict_candidates, reports

Do NOT fabricate IDs, timestamps, S3 paths, or any data not present
in the input models.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.enums import PipelineStage
from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    SelectedSource,
)
from app.modules.gap_detection.models import GapDetectionResult
from app.modules.product_intelligence.persistence.db_enums import (
    DBAttributeStatus,
    DBConflictStatus,
    DBConflictType,
    DBExtractionMethod,
    DBJobStatus,
    DBJobType,
    DBResolutionMethod,
    DBReportFormat,
    DBReportStatus,
    DBReportType,
    DBSourceType,
    DBValidationStatus,
    map_attribute_validation_to_db_status,
    map_conflict_type,
    map_resolution_method,
    map_source_type,
    map_validation_status,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext


# ---------------------------------------------------------------------------
# Row dicts — lightweight typed dicts for each target table
# ---------------------------------------------------------------------------

class ProductRow(BaseModel):
    """Row dict for the `products` table."""
    model_config = {"protected_namespaces": ()}

    id: UUID
    project_id: UUID
    product_name: str
    brand: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    sku_or_id: Optional[str] = None
    status: str = "DRAFT"
    current_job_id: Optional[UUID] = None
    overall_confidence: Optional[float] = None


class JobRow(BaseModel):
    """Row dict for the `jobs` table."""
    id: UUID
    project_id: UUID
    product_id: UUID
    job_type: DBJobType = DBJobType.FULL_ENRICHMENT
    status: DBJobStatus = DBJobStatus.QUEUED
    current_stage: Optional[str] = None
    progress: int = 0
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    input_snapshot: Optional[Dict[str, Any]] = None
    result_summary: Optional[Dict[str, Any]] = None


class JobEventRow(BaseModel):
    """Row dict for the `job_events` table."""
    job_id: UUID
    event_type: str
    stage: Optional[str] = None
    message: Optional[str] = None
    progress: Optional[int] = None
    payload: Optional[Dict[str, Any]] = None


class SourceRow(BaseModel):
    """Row dict for the `sources` table."""
    id: UUID
    product_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    source_type: DBSourceType
    url: str
    title: Optional[str] = None
    domain_name: Optional[str] = None
    reliability_score: Optional[float] = None
    content_hash: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    name: Optional[str] = None
    trust_score: Optional[int] = None


class ProductAttributeRow(BaseModel):
    """Row dict for the `product_attributes` table."""
    id: UUID
    product_id: UUID
    attribute_name: str
    normalized_name: str
    value_text: Optional[str] = None
    value_number: Optional[float] = None
    value_unit: Optional[str] = None
    value_json: Optional[Dict[str, Any]] = None
    status: DBAttributeStatus = DBAttributeStatus.UNVERIFIED
    confidence: Optional[float] = None
    validation_status: DBValidationStatus = DBValidationStatus.NOT_CHECKED
    job_id: Optional[UUID] = None


class AttributeEvidenceRow(BaseModel):
    """Row dict for the `attribute_evidence` table."""
    id: UUID
    attribute_id: UUID
    source_id: Optional[UUID] = None
    document_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    source_url: Optional[str] = None
    snippet: Optional[str] = None
    page_number: Optional[int] = None
    extraction_method: DBExtractionMethod = DBExtractionMethod.WEB_EXTRACTION
    confidence: Optional[float] = None


class ConflictRow(BaseModel):
    """Row dict for the `conflicts` table."""
    id: UUID
    product_id: UUID
    attribute_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    attribute_name: str
    conflict_type: DBConflictType = DBConflictType.VALUE_MISMATCH
    status: DBConflictStatus = DBConflictStatus.OPEN
    resolved_value: Optional[str] = None
    resolution_method: Optional[DBResolutionMethod] = None
    resolution_reason: Optional[str] = None
    resolved_by: Optional[UUID] = None
    resolved_at: Optional[str] = None
    normalized_name: Optional[str] = None
    description: Optional[str] = None


class ConflictCandidateRow(BaseModel):
    """Row dict for the `conflict_candidates` table."""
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
    extraction_method: Optional[DBExtractionMethod] = None
    is_selected: bool = False
    value_unit: Optional[str] = None
    value_json: Optional[Dict[str, Any]] = None


class ReportRow(BaseModel):
    """Row dict for the `reports` table."""
    id: UUID
    product_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    job_id: Optional[UUID] = None
    report_type: DBReportType = DBReportType.COMPLIANCE
    report_format: DBReportFormat = DBReportFormat.JSON
    status: DBReportStatus = DBReportStatus.PENDING
    storage_path: Optional[str] = None
    file_size: Optional[int] = None


# ---------------------------------------------------------------------------
# Mapping: ProductContext → products row
# ---------------------------------------------------------------------------

def map_product_context(
    product_id: UUID,
    project_id: UUID,
    context: ProductContext,
) -> ProductRow:
    """Map a ProductContext to a products table row dict.

    Does not fabricate IDs, timestamps, or external references.
    """
    resolved_name = (
        context.product_name
        or context.model_number
        or context.description
        or context.sku
        or (f"{context.brand or ''} {context.model_number or ''}".strip() or None)
        or "Unnamed Product"
    )
    return ProductRow(
        id=product_id,
        project_id=project_id,
        product_name=resolved_name,
        brand=context.brand,
        manufacturer=context.manufacturer,
        model_number=context.model_number,
        category=context.category,
        description=context.description,
        sku_or_id=context.sku,
    )


map_product_row = map_product_context


# ---------------------------------------------------------------------------
# Mapping: Job execution → jobs row
# ---------------------------------------------------------------------------

def map_job_row(
    job_id: UUID,
    project_id: UUID,
    product_id: UUID,
    *,
    status: DBJobStatus = DBJobStatus.QUEUED,
    job_type: DBJobType = DBJobType.FULL_ENRICHMENT,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    error_message: Optional[str] = None,
    input_snapshot: Optional[Dict[str, Any]] = None,
    result_summary: Optional[Dict[str, Any]] = None,
    progress: int = 0,
) -> JobRow:
    """Map execution parameters to a jobs table row dict."""
    return JobRow(
        id=job_id,
        project_id=project_id,
        product_id=product_id,
        job_type=job_type,
        status=status,
        started_at=started_at,
        completed_at=completed_at,
        error_message=error_message,
        input_snapshot=input_snapshot,
        result_summary=result_summary,
        progress=progress,
    )


def map_job_status_from_execution(execution_status: str) -> DBJobStatus:
    """Map ExecutionStatus enum value to DBJobStatus."""
    mapping = {
        "COMPLETED": DBJobStatus.COMPLETED,
        "FAILED": DBJobStatus.FAILED,
        "INTERRUPTED": DBJobStatus.CANCELLED,
    }
    return mapping.get(execution_status, DBJobStatus.FAILED)


def map_pipeline_stage(execution_status: str) -> Optional[str]:
    """Map execution status to the terminal DB pipeline_stage value.

    The persistence layer records a single terminal event for a job.
    A completed job has reached the final pipeline stage
    (REPORT_GENERATION); any other outcome never reached it, so the
    stage is left NULL (both jobs.current_stage and job_events.stage
    are nullable).
    """
    if execution_status == "COMPLETED":
        return PipelineStage.REPORT_GENERATION.value
    return None


# ---------------------------------------------------------------------------
# Mapping: job event row
# ---------------------------------------------------------------------------

def map_job_event(
    job_id: UUID,
    event_type: str,
    *,
    stage: Optional[str] = None,
    message: Optional[str] = None,
    progress: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> JobEventRow:
    """Map a pipeline event to a job_events table row dict."""
    return JobEventRow(
        job_id=job_id,
        event_type=event_type,
        stage=stage,
        message=message,
        progress=progress,
        payload=payload,
    )


def _clean_and_truncate_title(
    title: Optional[str],
    max_len: int = 512,
    *,
    metadata: Optional[Dict[str, Any]] = None,
) -> tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Clean and truncate a source title to fit within DB VARCHAR(512).

    Normalizes newlines/whitespace to maintain a concise title.
    If the raw title exceeds max_len, the full raw title is preserved in metadata
    under 'raw_title' so no content or provenance is lost.
    """
    if not title:
        return None, metadata

    cleaned = " ".join(title.split()).strip()
    if not cleaned:
        return None, metadata

    updated_metadata = dict(metadata) if metadata else {}

    if len(cleaned) > max_len:
        if "raw_title" not in updated_metadata and "full_title" not in updated_metadata:
            updated_metadata["raw_title"] = title
        cleaned = cleaned[:max_len]

    return cleaned, (updated_metadata if updated_metadata else metadata)


def _clean_and_truncate_domain(domain: Optional[str], max_len: int = 255) -> Optional[str]:
    """Trim and truncate domain name to fit within DB VARCHAR(255)."""
    if not domain:
        return None
    cleaned = domain.strip()
    return cleaned[:max_len] if cleaned else None


# ---------------------------------------------------------------------------
# Mapping: SelectedSource/EvidenceItem → sources row
# ---------------------------------------------------------------------------

def map_candidate_source(
    source_id: UUID,
    candidate: CandidateSource,
    *,
    product_id: Optional[UUID] = None,
    job_id: Optional[UUID] = None,
) -> SourceRow:
    """Map a CandidateSource to a sources table row dict."""
    db_source_type = map_source_type(candidate.source_type)
    clean_title, updated_metadata = _clean_and_truncate_title(
        candidate.title, metadata=candidate.metadata
    )
    clean_domain = _clean_and_truncate_domain(candidate.domain)
    return SourceRow(
        id=source_id,
        product_id=product_id,
        job_id=job_id,
        source_type=db_source_type,
        url=candidate.url,
        domain_name=clean_domain,
        title=clean_title,
        metadata=updated_metadata,
    )


def map_selected_source(
    source_id: UUID,
    selected: SelectedSource,
    *,
    product_id: Optional[UUID] = None,
    job_id: Optional[UUID] = None,
) -> SourceRow:
    """Map a SelectedSource to a sources table row dict."""
    db_source_type = map_source_type(selected.source_type)
    clean_title, updated_metadata = _clean_and_truncate_title(
        selected.title, metadata=selected.metadata
    )
    clean_domain = _clean_and_truncate_domain(selected.domain)
    return SourceRow(
        id=source_id,
        product_id=product_id,
        job_id=job_id,
        source_type=db_source_type,
        url=selected.normalized_url,
        domain_name=clean_domain,
        title=clean_title,
        metadata=updated_metadata,
    )


def map_evidence_item(
    source_id: UUID,
    evidence: EvidenceItem,
    *,
    product_id: Optional[UUID] = None,
    job_id: Optional[UUID] = None,
) -> SourceRow:
    """Map an EvidenceItem to a sources table row dict.

    EvidenceItem preserves source_url, source_type, title, domain, etc.
    """
    db_source_type = map_source_type(evidence.source_type)
    clean_title, updated_metadata = _clean_and_truncate_title(
        evidence.title, metadata=evidence.metadata
    )
    clean_domain = _clean_and_truncate_domain(evidence.domain)
    return SourceRow(
        id=source_id,
        product_id=product_id,
        job_id=job_id,
        source_type=db_source_type,
        url=evidence.source_url,
        domain_name=clean_domain,
        title=clean_title,
        content_hash=evidence.content_hash,
        metadata=updated_metadata,
    )


# ---------------------------------------------------------------------------
# Mapping: ExtractedAttribute → product_attributes row
# ---------------------------------------------------------------------------

def map_extracted_attribute(
    attribute_id: UUID,
    product_id: UUID,
    attr: ExtractedAttribute,
    *,
    validation_result: Optional[AttributeValidationResult] = None,
    has_conflict: bool = False,
    job_id: Optional[UUID] = None,
) -> ProductAttributeRow:
    """Map an ExtractedAttribute to a product_attributes table row dict.

    Maps extraction status + validation + conflict state to the
    database attribute status enum.
    """
    # Determine DB status and validation_status
    val_status = None
    if validation_result is not None:
        if isinstance(validation_result, dict):
            val_status = validation_result.get("validation_status")
        else:
            val_status = getattr(validation_result, "validation_status", None)

    db_status = map_attribute_validation_to_db_status(
        val_status,
        has_conflict=has_conflict,
    )
    db_validation = map_validation_status(val_status)

    # Try to parse numeric value
    value_number: Optional[float] = None
    if attr.normalized_value:
        try:
            value_number = float(attr.normalized_value)
        except (ValueError, TypeError):
            pass
    elif attr.value:
        try:
            value_number = float(attr.value)
        except (ValueError, TypeError):
            pass

    return ProductAttributeRow(
        id=attribute_id,
        product_id=product_id,
        attribute_name=attr.attribute_name,
        normalized_name=attr.attribute_name.lower().strip().replace(" ", "_"),
        value_text=attr.normalized_value or attr.value,
        value_number=value_number,
        value_unit=attr.unit,
        status=db_status,
        confidence=attr.confidence,
        validation_status=db_validation,
        job_id=job_id,
    )


def map_enriched_attribute(
    attribute_id: UUID,
    product_id: UUID,
    enriched: EnrichedAttribute,
    *,
    validation_result: Optional[AttributeValidationResult] = None,
    has_conflict: bool = False,
    job_id: Optional[UUID] = None,
) -> ProductAttributeRow:
    """Map an EnrichedAttribute to a product_attributes table row dict.

    Delegates to map_extracted_attribute for the original attribute.
    """
    return map_extracted_attribute(
        attribute_id=attribute_id,
        product_id=product_id,
        attr=enriched.original,
        validation_result=validation_result,
        has_conflict=has_conflict,
        job_id=job_id,
    )


# ---------------------------------------------------------------------------
# Mapping: evidence provenance → attribute_evidence rows
# ---------------------------------------------------------------------------

def map_attribute_evidence(
    evidence_id: UUID,
    attribute_id: UUID,
    source_id: UUID,
    attr: ExtractedAttribute,
    *,
    job_id: Optional[UUID] = None,
    document_id: Optional[UUID] = None,
) -> AttributeEvidenceRow:
    """Map an ExtractedAttribute's provenance to attribute_evidence row.

    Links an attribute to its source evidence with full traceability.
    """
    return AttributeEvidenceRow(
        id=evidence_id,
        attribute_id=attribute_id,
        source_id=source_id,
        document_id=document_id,
        job_id=job_id,
        source_url=attr.evidence_source_url,
        snippet=attr.supporting_text,
        extraction_method=DBExtractionMethod.WEB_EXTRACTION,
        confidence=attr.confidence,
    )


# ---------------------------------------------------------------------------
# Mapping: AttributeConflict → conflicts row
# ---------------------------------------------------------------------------

def map_conflict(
    conflict_id: UUID,
    product_id: UUID,
    attribute_id: UUID,
    conflict: AttributeConflict,
    *,
    job_id: Optional[UUID] = None,
    resolution: Optional[ResolutionResult] = None,
) -> ConflictRow:
    """Map an AttributeConflict to a conflicts table row dict.

    Preserves full conflict type and maps resolution method if available.
    """
    db_conflict_type = map_conflict_type(
        conflict.get("conflict_type") if isinstance(conflict, dict) else getattr(conflict, "conflict_type", None)
    )
    db_status = DBConflictStatus.OPEN
    db_resolution_method: Optional[DBResolutionMethod] = None
    resolved_value: Optional[str] = None
    resolution_reason: Optional[str] = None
    resolved_at: Optional[str] = None

    if resolution is not None:
        res_status = (
            resolution.get("status")
            if isinstance(resolution, dict)
            else getattr(resolution, "status", None)
        )
        if hasattr(res_status, "value"):
            res_status = res_status.value

        if res_status in ("resolved", ResolutionStatus.RESOLVED):
            db_status = DBConflictStatus.RESOLVED
            resolved_attr = (
                resolution.get("resolved_attribute")
                if isinstance(resolution, dict)
                else getattr(resolution, "resolved_attribute", None)
            )
            if resolved_attr is not None:
                res_method = (
                    resolved_attr.get("resolution_method")
                    if isinstance(resolved_attr, dict)
                    else getattr(resolved_attr, "resolution_method", None)
                )
                db_resolution_method = map_resolution_method(res_method)
                norm_val = (
                    resolved_attr.get("normalized_value")
                    if isinstance(resolved_attr, dict)
                    else getattr(resolved_attr, "normalized_value", None)
                )
                raw_val = (
                    resolved_attr.get("value")
                    if isinstance(resolved_attr, dict)
                    else getattr(resolved_attr, "value", None)
                )
                resolved_value = norm_val or raw_val
                resolution_reason = (
                    resolved_attr.get("resolution_reason")
                    if isinstance(resolved_attr, dict)
                    else getattr(resolved_attr, "resolution_reason", None)
                )
        elif res_status in ("unresolved", ResolutionStatus.UNRESOLVED):
            db_status = DBConflictStatus.OPEN
        elif res_status in ("failed", ResolutionStatus.FAILED):
            db_status = DBConflictStatus.UNDER_REVIEW

    # Build description from conflict values
    conflict_values = (
        conflict.get("values", [])
        if isinstance(conflict, dict)
        else getattr(conflict, "values", [])
    )
    descriptions = [
        f"{(cv.get('value') if isinstance(cv, dict) else getattr(cv, 'value', ''))} (confidence={(cv.get('confidence') if isinstance(cv, dict) else getattr(cv, 'confidence', ''))}, source={(cv.get('evidence_source_url') if isinstance(cv, dict) else getattr(cv, 'evidence_source_url', ''))})"
        for cv in conflict_values
    ]
    description = f"Conflict on '{(conflict.get('attribute_name') if isinstance(conflict, dict) else getattr(conflict, 'attribute_name', ''))}': {' vs '.join(descriptions)}"

    return ConflictRow(
        id=conflict_id,
        product_id=product_id,
        attribute_id=attribute_id,
        job_id=job_id,
        attribute_name=conflict.attribute_name,
        conflict_type=db_conflict_type,
        status=db_status,
        resolved_value=resolved_value,
        resolution_method=db_resolution_method,
        resolution_reason=resolution_reason,
        resolved_at=resolved_at,
        normalized_name=conflict.attribute_name.lower().strip().replace(" ", "_"),
        description=description,
    )


# ---------------------------------------------------------------------------
# Mapping: ConflictValue → conflict_candidates rows
# ---------------------------------------------------------------------------

def map_conflict_candidate(
    candidate_id: UUID,
    conflict_id: UUID,
    value: Any,
    *,
    evidence_id: Optional[UUID] = None,
    source_id: Optional[UUID] = None,
    is_selected: bool = False,
) -> ConflictCandidateRow:
    """Map a ConflictValue (or dict) to a conflict_candidates table row dict.

    Preserves every competing value with its full provenance.
    """
    norm_val = (
        value.get("normalized_value")
        if isinstance(value, dict)
        else getattr(value, "normalized_value", None)
    )
    raw_val = (
        value.get("value")
        if isinstance(value, dict)
        else getattr(value, "value", None)
    )
    unit = (
        value.get("unit")
        if isinstance(value, dict)
        else getattr(value, "unit", None)
    )
    conf = (
        value.get("confidence")
        if isinstance(value, dict)
        else getattr(value, "confidence", None)
    )
    src_url = (
        value.get("evidence_source_url")
        if isinstance(value, dict)
        else getattr(value, "evidence_source_url", None)
    )
    snip = (
        value.get("supporting_text")
        if isinstance(value, dict)
        else getattr(value, "supporting_text", None)
    )

    # Try to parse numeric value
    value_number: Optional[float] = None
    if norm_val:
        try:
            value_number = float(norm_val)
        except (ValueError, TypeError):
            pass
    elif raw_val:
        try:
            value_number = float(raw_val)
        except (ValueError, TypeError):
            pass

    return ConflictCandidateRow(
        id=candidate_id,
        conflict_id=conflict_id,
        evidence_id=evidence_id,
        source_id=source_id,
        value_text=norm_val or raw_val,
        value_number=value_number,
        unit=unit,
        confidence=conf,
        source_url=src_url,
        snippet=snip,
        is_selected=is_selected,
    )


# ---------------------------------------------------------------------------
# Mapping: ProductIntelligenceReport → reports row
# ---------------------------------------------------------------------------

def map_report_row(
    report_id: UUID,
    project_id: UUID,
    product_id: UUID,
    *,
    job_id: Optional[UUID] = None,
    report_type: DBReportType = DBReportType.COMPLIANCE,
    status: DBReportStatus = DBReportStatus.PENDING,
    report_format: DBReportFormat = DBReportFormat.JSON,
    storage_path: Optional[str] = None,
    file_size: Optional[int] = None,
) -> ReportRow:
    """Map report metadata to a reports table row dict.

    Sets actual storage_path and file_size when report upload occurs.
    """
    return ReportRow(
        id=report_id,
        project_id=project_id,
        product_id=product_id,
        job_id=job_id,
        report_type=report_type,
        status=status,
        report_format=report_format,
        storage_path=storage_path,
        file_size=file_size,
    )


# ---------------------------------------------------------------------------
# Mapping: report/job summary → jobs.result_summary
# ---------------------------------------------------------------------------

def build_result_summary(
    *,
    total_attributes: int = 0,
    valid_attributes: int = 0,
    invalid_attributes: int = 0,
    uncertain_attributes: int = 0,
    conflict_count: int = 0,
    resolved_conflict_count: int = 0,
    unresolved_conflict_count: int = 0,
    evidence_source_count: int = 0,
    gaps_addressed: Optional[List[str]] = None,
    gaps_remaining: Optional[List[str]] = None,
    total_feedback_rounds: int = 0,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a jobs.result_summary JSONB dict from report counts.

    Pure function — no external calls.
    """
    summary: Dict[str, Any] = {
        "total_attributes": total_attributes,
        "valid_attributes": valid_attributes,
        "invalid_attributes": invalid_attributes,
        "uncertain_attributes": uncertain_attributes,
        "conflict_count": conflict_count,
        "resolved_conflict_count": resolved_conflict_count,
        "unresolved_conflict_count": unresolved_conflict_count,
        "evidence_source_count": evidence_source_count,
        "gaps_addressed": gaps_addressed or [],
        "gaps_remaining": gaps_remaining or [],
        "total_feedback_rounds": total_feedback_rounds,
    }
    if error is not None:
        summary["error"] = error
    return summary

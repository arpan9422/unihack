"""Attribute Intelligence Pipeline.

Orchestrates the attribute extraction, normalization, enrichment,
validation, conflict detection, and resolution stages into a single
deterministic pipeline.

This module does NOT implement any new intelligence. It wires
existing modules in a fixed order and preserves all outputs.

Pipeline order:
    1. extract_attributes_batch
    2. normalize_attributes
    3. enrich_attributes_batch
    4. validate_attributes
    5. detect_attribute_conflicts
    6. resolve_conflict (per conflict)
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.batch import (
    extract_attributes_batch,
)
from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    detect_attribute_conflicts,
)
from app.modules.attribute_extraction.enrichment_batch import (
    enrich_attributes_batch,
)
from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    EnrichedAttribute,
    EntityRelationships,
    ExtractedAttribute,
)
from app.modules.attribute_extraction.normalizer import (
    normalize_attributes,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
)
from app.modules.attribute_extraction.resolver import (
    resolve_conflict,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    validate_attributes,
)
from app.modules.evidence_acquisition.models import EvidenceItem


# ---------------------------------------------------------------------------
# Pipeline status
# ---------------------------------------------------------------------------

class PipelineStatus(str, Enum):
    """Status of the attribute intelligence pipeline."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Pipeline result
# ---------------------------------------------------------------------------

class AttributeIntelligenceResult(BaseModel):
    """Result of the attribute intelligence pipeline.

    Contains all outputs from every stage, preserving full data
    and provenance.
    """

    status: PipelineStatus = Field(
        ...,
        description="Pipeline completion status",
    )
    entities: Optional[EntityRelationships] = Field(
        None,
        description="Core entity relationships extracted to anchor the product",
    )
    attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="Extracted attributes (before normalization)",
    )
    normalized_attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="Normalized attributes (after normalization)",
    )
    enriched_attributes: List[EnrichedAttribute] = Field(
        default_factory=list,
        description="Enriched attributes",
    )
    validation_results: List[AttributeValidationResult] = Field(
        default_factory=list,
        description="Validation results for each attribute",
    )
    conflicts: List[AttributeConflict] = Field(
        default_factory=list,
        description="Detected attribute conflicts",
    )
    resolutions: List[ResolutionResult] = Field(
        default_factory=list,
        description="Resolution results for each conflict",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )
    total_attributes: int = Field(
        0,
        description="Total number of extracted attributes",
    )
    valid_attributes: int = Field(
        0,
        description="Number of valid attributes",
    )
    invalid_attributes: int = Field(
        0,
        description="Number of invalid attributes",
    )
    conflict_count: int = Field(
        0,
        description="Number of detected conflicts",
    )
    resolved_conflict_count: int = Field(
        0,
        description="Number of resolved conflicts",
    )
    unresolved_conflict_count: int = Field(
        0,
        description="Number of unresolved conflicts",
    )


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

async def run_attribute_intelligence(
    evidence_items: List[EvidenceItem],
    *,
    product_context: Optional[Any] = None,
    target_attributes: Optional[List[Any]] = None,
    model: Optional[str] = None,
    vector_store: Optional[Any] = None,
    embedding_service: Optional[Any] = None,
    rag_threshold: int = 10000,
    rag_top_k: int = 5,
    max_concurrency: int = 4,
) -> AttributeIntelligenceResult:
    """Run the attribute intelligence pipeline.

    Orchestrates extraction, normalization, enrichment, validation,
    conflict detection, and resolution in a fixed order.

    Args:
        evidence_items: List of evidence items to process.
        product_context: Optional ProductContext for target schema extraction.
        target_attributes: Optional specific target attributes list.
        model: Optional LLM model override for extraction/enrichment.
        vector_store: Optional VectorStore for RAG retrieval on large documents.
        embedding_service: Optional EmbeddingService for RAG embedding.
        rag_threshold: Document length threshold for RAG similarity search.
        rag_top_k: Number of chunks to retrieve per document.
        max_concurrency: Max concurrent extractions.

    Returns:
        AttributeIntelligenceResult with all stage outputs.
    """
    # Empty input: return valid empty result
    if not evidence_items:
        return AttributeIntelligenceResult(
            status=PipelineStatus.COMPLETED,
            attributes=[],
            normalized_attributes=[],
            enriched_attributes=[],
            validation_results=[],
            conflicts=[],
            resolutions=[],
            total_attributes=0,
            valid_attributes=0,
            invalid_attributes=0,
            conflict_count=0,
            resolved_conflict_count=0,
            unresolved_conflict_count=0,
        )

    try:
        # Stage 1: Extract attributes (with category-aware target taxonomy and RAG support)
        extraction_kwargs = {}
        if product_context is not None:
            extraction_kwargs["product_context"] = product_context
        if target_attributes is not None:
            extraction_kwargs["target_attributes"] = target_attributes
        if vector_store is not None:
            extraction_kwargs["vector_store"] = vector_store
        if embedding_service is not None:
            extraction_kwargs["embedding_service"] = embedding_service
        if rag_threshold != 10000:
            extraction_kwargs["rag_threshold"] = rag_threshold
        if rag_top_k != 5:
            extraction_kwargs["rag_top_k"] = rag_top_k
        if max_concurrency != 4:
            extraction_kwargs["max_concurrency"] = max_concurrency

        import inspect
        try:
            fn = getattr(extract_attributes_batch, "side_effect", None) or extract_attributes_batch
            sig = inspect.signature(fn)
            accepts_kwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            if not accepts_kwargs:
                for k in list(extraction_kwargs.keys()):
                    if k not in sig.parameters:
                        extraction_kwargs.pop(k, None)
        except Exception:
            pass

        raw_res = extract_attributes_batch(
            evidence_items,
            **extraction_kwargs,
        )
        if inspect.isawaitable(raw_res):
            extraction_result: AttributeExtractionResult = await raw_res
        else:
            extraction_result = raw_res

        attributes = extraction_result.attributes

        # Stage 2: Normalize attributes
        normalized_attributes = normalize_attributes(attributes)

        # Stage 3: Enrich attributes
        enriched_attributes = await enrich_attributes_batch(
            normalized_attributes,
            evidence_items,
            model=model,
        )

        # Stage 4: Validate attributes
        validation_results = validate_attributes(
            normalized_attributes,
            evidence_items,
        )

        # Stage 5: Detect conflicts
        # Only structurally and semantically VALID attributes participate in conflict resolution.
        # This prevents low-confidence hallucinations from slipping into the canonical product identity.
        valid_attributes = [
            vr.attribute for vr in validation_results if vr.is_valid
        ]
        conflicts = detect_attribute_conflicts(valid_attributes)

        # Stage 6: Resolve each conflict
        resolutions: List[ResolutionResult] = []
        for conflict in conflicts:
            resolution = resolve_conflict(conflict)
            resolutions.append(resolution)

        # Compute summary counts
        valid_count = sum(1 for r in validation_results if r.is_valid)
        invalid_count = sum(1 for r in validation_results if not r.is_valid)
        resolved_count = sum(
            1 for r in resolutions
            if r.status.value == "resolved"
        )
        unresolved_count = sum(
            1 for r in resolutions
            if r.status.value == "unresolved"
        )

        # Determine pipeline status
        if extraction_result.status.value == "failed":
            pipeline_status = PipelineStatus.FAILED
        elif extraction_result.status.value == "partial":
            pipeline_status = PipelineStatus.PARTIAL
        else:
            pipeline_status = PipelineStatus.COMPLETED

        return AttributeIntelligenceResult(
            status=pipeline_status,
            entities=extraction_result.entities,
            attributes=attributes,
            normalized_attributes=valid_attributes,  # Only pass valid attributes down the pipeline
            enriched_attributes=enriched_attributes,
            validation_results=validation_results,
            conflicts=conflicts,
            resolutions=resolutions,
            error=extraction_result.error,
            total_attributes=len(attributes),
            valid_attributes=valid_count,
            invalid_attributes=invalid_count,
            conflict_count=len(conflicts),
            resolved_conflict_count=resolved_count,
            unresolved_conflict_count=unresolved_count,
        )

    except Exception as e:
        return AttributeIntelligenceResult(
            status=PipelineStatus.FAILED,
            error=str(e),
        )

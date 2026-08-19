"""Attribute Extraction models, contracts, and extraction services.

This module defines the typed data models, single-evidence extraction,
batch extraction, deterministic normalization, enrichment contract,
single-attribute enrichment, batch enrichment, deterministic validation,
deterministic conflict detection, conflict resolution contracts,
deterministic source-priority conflict resolution, deterministic
confidence-based conflict resolution, and combined deterministic
conflict resolution for the Attribute Extraction pipeline stage.

Architecture::

    EvidenceItem[]
        ↓
    extract_attributes_batch() → AttributeExtractionResult
        ↓  (sequential per-evidence)
    extract_attributes() → List[ExtractedAttribute]
        ↓
    normalize_attributes() → List[ExtractedAttribute]  (deterministic)
        ↓
    enrich_attributes_batch() → List[EnrichedAttribute]  (sequential per-attribute)
        ↓  (calls enrich_attribute() for each matched pair)
    enrich_attribute() → EnrichedAttribute  (LLM-grounded)
        ↓
    validate_attributes() → List[AttributeValidationResult]  (deterministic)
        ↓
    detect_attribute_conflicts() → List[AttributeConflict]  (deterministic)
        ↓
    resolve_conflict() → ResolutionResult  (combined, deterministic)
    resolve_conflict_by_source_priority() → ResolutionResult  (deterministic)
    resolve_conflict_by_confidence() → ResolutionResult  (deterministic)
        ↓
    later stages

All models are JSON-serializable and checkpoint-safe.
"""
from app.modules.attribute_extraction.batch import (
    extract_attributes_batch,
)
from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
    detect_attribute_conflicts,
)
from app.modules.attribute_extraction.enricher import (
    enrich_attribute,
)
from app.modules.attribute_extraction.enrichment_batch import (
    enrich_attributes_batch,
)
from app.modules.attribute_extraction.extractor import (
    extract_attributes,
)
from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractionStatus,
    ExtractedAttribute,
)
from app.modules.attribute_extraction.normalizer import (
    normalize_attribute,
    normalize_attributes,
)
from app.modules.attribute_extraction.state import (
    AttributeExtractionState,
    create_initial_state,
    state_to_result,
)
from app.modules.attribute_extraction.resolution import (
    ResolvedAttribute,
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.source_priority_resolver import (
    SOURCE_PRIORITY_MAP,
    resolve_conflict_by_source_priority,
)
from app.modules.attribute_extraction.confidence_resolver import (
    resolve_conflict_by_confidence,
)
from app.modules.attribute_extraction.resolver import (
    resolve_conflict,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
    run_attribute_intelligence,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
    validate_attribute,
    validate_attributes,
)

__all__ = [
    "extract_attributes",
    "extract_attributes_batch",
    "enrich_attribute",
    "enrich_attributes_batch",
    "normalize_attribute",
    "normalize_attributes",
    "validate_attribute",
    "validate_attributes",
    "detect_attribute_conflicts",
    "ExtractedAttribute",
    "ExtractionStatus",
    "AttributeExtractionStatus",
    "AttributeExtractionResult",
    "EnrichmentStatus",
    "EnrichedAttribute",
    "ValidationStatus",
    "AttributeValidationResult",
    "ConflictType",
    "ConflictValue",
    "AttributeConflict",
    "ResolvedAttribute",
    "ResolutionMethod",
    "ResolutionResult",
    "ResolutionStatus",
    "SOURCE_PRIORITY_MAP",
    "resolve_conflict_by_source_priority",
    "resolve_conflict_by_confidence",
    "resolve_conflict",
    "AttributeIntelligenceResult",
    "PipelineStatus",
    "run_attribute_intelligence",
    "AttributeExtractionState",
    "create_initial_state",
    "state_to_result",
]

"""Targeted Reanalysis pipeline.

Orchestrates a second-pass intelligence cycle using additional sources
discovered specifically for detected gaps. Reuses existing Evidence
Acquisition and Attribute Intelligence pipelines — no duplication.

This module does NOT:
- Call the web acquisition service directly
- Call LLM directly
- Duplicate extraction logic
- Duplicate enrichment logic
- Duplicate validation logic
- Duplicate conflict detection
- Duplicate resolution logic
- Implement retry logic
- Implement agent loops
"""
from __future__ import annotations

import copy
import logging
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.models import ExtractedAttribute
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    run_attribute_intelligence,
)
from app.modules.evidence_acquisition.models import (
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
    acquire_and_analyze_evidence,
)
from app.modules.source_discovery.models import CandidateSource

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class TargetedReanalysisError(Exception):
    """Base exception for targeted reanalysis errors."""


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

class TargetedReanalysisStatus(str, Enum):
    """Status of the targeted reanalysis pipeline."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

class TargetedReanalysisResult(BaseModel):
    """Result of the targeted reanalysis pipeline.

    Preserves both original (first-pass) intelligence and additional
    (second-pass) intelligence from targeted sources. Never overwrites
    the original intelligence.
    """

    status: TargetedReanalysisStatus = Field(
        ...,
        description="Pipeline completion status",
    )
    existing_intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Original first-pass intelligence (never mutated)",
    )
    additional_evidence_result: Optional[EvidenceAttributePipelineResult] = Field(
        None,
        description="Evidence acquisition result from targeted sources",
    )
    additional_intelligence_result: Optional[AttributeIntelligenceResult] = Field(
        None,
        description="Attribute intelligence result from targeted sources",
    )
    additional_attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="All attributes extracted from targeted sources",
    )
    targeted_attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="Attributes identified as targeting specific gaps",
    )
    unresolved_gaps_addressed: List[str] = Field(
        default_factory=list,
        description="Gap attribute names that were addressed by targeted sources",
    )
    unresolved_gaps_remaining: List[str] = Field(
        default_factory=list,
        description="Gap attribute names that remain unresolved",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _candidate_to_selected(candidate: CandidateSource) -> SelectedSource:
    """Convert a CandidateSource to a SelectedSource.

    Preserves all provenance fields including targeted gap metadata.
    """
    metadata = dict(candidate.metadata)
    selection_rank = metadata.pop("selection_rank", 0)
    selection_reason = metadata.pop("selection_reason", "selected")
    search_provenance = metadata.pop("search_provenance", {})

    return SelectedSource(
        normalized_url=candidate.url,
        original_url=metadata.get("original_url"),
        source_type=candidate.source_type.value,
        title=candidate.title,
        domain=candidate.domain,
        selection_rank=selection_rank,
        selection_reason=selection_reason,
        search_provenance=search_provenance,
        metadata=metadata,
    )


def _identify_targeted_attributes(
    attributes: List[ExtractedAttribute],
) -> List[ExtractedAttribute]:
    """Identify attributes that came from targeted discovery sources.

    An attribute is considered targeted if its metadata contains
    'targeted_gap_attribute', which is set by the targeted discovery
    provenance system.
    """
    return [
        attr for attr in attributes
        if "targeted_gap_attribute" in attr.metadata
    ]


def _match_gap_addressing(
    targeted_attributes: List[ExtractedAttribute],
    additional_intelligence: Optional[AttributeIntelligenceResult],
    unresolved_gaps: List[str],
) -> tuple[List[str], List[str]]:
    """Match targeted attributes to gaps and determine addressing status.

    Uses deterministic matching on normalized attribute_name ↔ targeted_gap_attribute.

    Returns:
        Tuple of (addressed, remaining) gap attribute names.
    """
    addressed: List[str] = []
    remaining: list[str] = list(unresolved_gaps)

    if not additional_intelligence:
        return addressed, remaining

    # Build lookup: attribute_name → best attribute from additional intelligence
    attr_by_name: Dict[str, ExtractedAttribute] = {}
    for attr in additional_intelligence.normalized_attributes:
        key = attr.attribute_name.strip().lower()
        if key not in attr_by_name or attr.confidence > attr_by_name[key].confidence:
            attr_by_name[key] = attr

    # Also check resolved conflicts for valid values
    resolved_names: set[str] = set()
    unresolved_conflict_names: set[str] = set()
    for resolution in additional_intelligence.resolutions:
        if resolution.resolved_attribute is not None:
            resolved_names.add(resolution.attribute_name.strip().lower())
        else:
            unresolved_conflict_names.add(resolution.attribute_name.strip().lower())

    for gap_name in unresolved_gaps:
        key = gap_name.strip().lower()
        attr = attr_by_name.get(key)

        if attr is not None:
            if key in unresolved_conflict_names:
                # Attribute has an unresolved conflict → still unresolved
                pass
            elif attr.status.value == "extracted":
                # Valid extracted attribute → addressed
                addressed.append(gap_name)
                remaining.remove(gap_name)
            elif attr.status.value == "uncertain":
                # Uncertain → still unresolved
                pass
            else:
                # FAILED status → still unresolved
                pass
        elif key in resolved_names:
            # Conflict was resolved → addressed
            addressed.append(gap_name)
            remaining.remove(gap_name)

    return addressed, remaining


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

async def run_targeted_reanalysis(
    selected_sources: List[CandidateSource | SelectedSource],
    *,
    existing_intelligence: AttributeIntelligenceResult,
    model: Optional[str] = None,
) -> TargetedReanalysisResult:
    """Run targeted reanalysis using additional gap-specific sources.

    Fetches evidence from targeted sources and runs attribute intelligence,
    then merges results with the existing first-pass intelligence without
    overwriting it.

    Args:
        selected_sources: Additional sources from targeted discovery.
            Can be CandidateSource (from TargetedDiscoveryResult) or
            SelectedSource (already converted).
        existing_intelligence: Original first-pass intelligence (never mutated).
        model: Optional LLM model override.

    Returns:
        TargetedReanalysisResult with both original and additional intelligence.
    """
    # Defensive copy — never mutate original
    existing_copy = copy.deepcopy(existing_intelligence)

    # Empty input: return valid result preserving existing intelligence
    if not selected_sources:
        return TargetedReanalysisResult(
            status=TargetedReanalysisStatus.COMPLETED,
            existing_intelligence=existing_copy,
        )

    # Convert CandidateSource → SelectedSource if needed
    converted: List[SelectedSource] = []
    for src in selected_sources:
        if isinstance(src, SelectedSource):
            converted.append(src)
        elif isinstance(src, CandidateSource):
            converted.append(_candidate_to_selected(src))
        else:
            raise TargetedReanalysisError(
                f"Unsupported source type: {type(src).__name__}"
            )

    # Collect unresolved gaps from targeted metadata
    unresolved_gaps: List[str] = []
    seen_gaps: set[str] = set()
    for src in converted:
        gap_attr = src.metadata.get("targeted_gap_attribute")
        if gap_attr and gap_attr not in seen_gaps:
            unresolved_gaps.append(gap_attr)
            seen_gaps.add(gap_attr)

    # Run Evidence Acquisition + Attribute Intelligence
    try:
        evidence_result = await acquire_and_analyze_evidence(
            converted,
            model=model,
        )
    except Exception as exc:
        return TargetedReanalysisResult(
            status=TargetedReanalysisStatus.FAILED,
            existing_intelligence=existing_copy,
            error=f"Evidence + Attribute pipeline failed: {exc}",
            unresolved_gaps_remaining=unresolved_gaps,
        )

    # Extract additional intelligence from the pipeline result
    additional_intelligence: Optional[AttributeIntelligenceResult] = None
    if (
        evidence_result.intelligence_result is not None
        and evidence_result.status != EvidenceAttributePipelineStatus.FAILED
    ):
        additional_intelligence = AttributeIntelligenceResult.model_validate(
            evidence_result.intelligence_result
        )

    # Collect all additional attributes
    additional_attributes: List[ExtractedAttribute] = []
    if additional_intelligence:
        additional_attributes = list(additional_intelligence.normalized_attributes)

    # Identify targeted attributes
    targeted_attributes = _identify_targeted_attributes(additional_attributes)

    # Match gaps
    addressed, remaining = _match_gap_addressing(
        targeted_attributes,
        additional_intelligence,
        unresolved_gaps,
    )

    # Determine status
    if evidence_result.status == EvidenceAttributePipelineStatus.FAILED:
        status = TargetedReanalysisStatus.FAILED
    elif evidence_result.status == EvidenceAttributePipelineStatus.PARTIAL:
        status = TargetedReanalysisStatus.PARTIAL
    elif remaining and addressed:
        status = TargetedReanalysisStatus.PARTIAL
    else:
        status = TargetedReanalysisStatus.COMPLETED

    return TargetedReanalysisResult(
        status=status,
        existing_intelligence=existing_copy,
        additional_evidence_result=evidence_result,
        additional_intelligence_result=additional_intelligence,
        additional_attributes=additional_attributes,
        targeted_attributes=targeted_attributes,
        unresolved_gaps_addressed=addressed,
        unresolved_gaps_remaining=remaining,
    )

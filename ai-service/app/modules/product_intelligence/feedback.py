"""Product Intelligence Feedback Loop.

Orchestrates a bounded feedback cycle:

1. Initial Product Intelligence
2. Gap Detection
3. Targeted Discovery (if actionable gaps)
4. Targeted Re-analysis (if sources found)
5. Repeat until no progress, no actionable gaps, or max rounds

This module does NOT:
- Call LLM directly
- Call the web acquisition service directly
- Implement extraction/enrichment/validation/conflict logic
- Implement search/selection logic
- Create new intelligence algorithms
- Modify existing pipeline algorithms
- Implement retry/agent-loop logic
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
    PipelineStatus,
)
from app.modules.evidence_acquisition.models import SelectedSource
from app.modules.gap_detection.detector import detect_attribute_gaps
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.modules.targeted_discovery.executor import execute_targeted_discovery
from app.modules.targeted_discovery.models import TargetedDiscoveryResult
from app.modules.targeted_reanalysis.pipeline import (
    TargetedReanalysisResult,
    run_targeted_reanalysis,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_FEEDBACK_ROUNDS = 3


# ---------------------------------------------------------------------------
# Default expected attributes taxonomy
# ---------------------------------------------------------------------------

DEFAULT_EXPECTED_ATTRIBUTES: List[ExpectedAttribute] = [
    ExpectedAttribute(name="brand", required=True, description="Product brand or manufacturer", category="core"),
    ExpectedAttribute(name="model_number", required=True, description="Model or part number", category="core"),
    ExpectedAttribute(name="product_name", required=True, description="Product name", category="core"),
    ExpectedAttribute(name="category", required=False, description="Product category", category="core"),
    ExpectedAttribute(name="weight", required=False, description="Product weight", category="physical"),
    ExpectedAttribute(name="dimensions", required=False, description="Product dimensions (L×W×H)", category="physical"),
    ExpectedAttribute(name="material", required=False, description="Primary material", category="physical"),
    ExpectedAttribute(name="color", required=False, description="Product color", category="physical"),
    ExpectedAttribute(name="warranty", required=False, description="Warranty period", category="commercial"),
    ExpectedAttribute(name="price", required=False, description="Product price", category="commercial"),
]


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

class ProductIntelligenceFeedbackStatus(str, Enum):
    """Status of the feedback loop."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Round result
# ---------------------------------------------------------------------------

class ProductIntelligenceFeedbackRound(BaseModel):
    """Result of a single feedback round."""

    round_number: int = Field(..., description="Round number (0 = initial)")
    intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Intelligence result from this round",
    )
    gap_result: GapDetectionResult = Field(
        ...,
        description="Gap detection result for this round",
    )
    targeted_discovery: Optional[TargetedDiscoveryResult] = Field(
        None,
        description="Targeted discovery result (rounds ≥ 1)",
    )
    targeted_reanalysis: Optional[TargetedReanalysisResult] = Field(
        None,
        description="Targeted re-analysis result (rounds ≥ 1)",
    )
    gaps_before: int = Field(
        ...,
        description="Number of actionable gaps before this round",
    )
    gaps_addressed: List[str] = Field(
        default_factory=list,
        description="Gap attribute names addressed in this round",
    )
    gaps_remaining: List[str] = Field(
        default_factory=list,
        description="Gap attribute names remaining after this round",
    )
    new_gaps: List[str] = Field(
        default_factory=list,
        description="New gaps discovered in this round",
    )
    progress_made: bool = Field(
        ...,
        description="Whether meaningful progress was made",
    )
    status: str = Field(
        ...,
        description="Round status: completed, partial, failed",
    )


# ---------------------------------------------------------------------------
# Feedback result
# ---------------------------------------------------------------------------

class ProductIntelligenceFeedbackResult(BaseModel):
    """Complete result of the bounded feedback loop."""

    status: ProductIntelligenceFeedbackStatus = Field(
        ...,
        description="Overall feedback loop status",
    )
    product_context: ProductContext = Field(
        ...,
        description="Original product context",
    )
    initial_intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Intelligence from the initial Product Intelligence run",
    )
    final_intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Best available intelligence after all rounds",
    )
    rounds: List[ProductIntelligenceFeedbackRound] = Field(
        default_factory=list,
        description="All round results",
    )
    final_gaps: GapDetectionResult = Field(
        ...,
        description="Final gap detection result",
    )
    total_rounds: int = Field(
        ...,
        description="Total number of rounds executed",
    )
    gaps_initial: int = Field(
        ...,
        description="Number of gaps in initial detection",
    )
    gaps_final: int = Field(
        ...,
        description="Number of gaps in final detection",
    )
    gaps_addressed: List[str] = Field(
        default_factory=list,
        description="All gap attribute names addressed across all rounds",
    )
    gaps_remaining: List[str] = Field(
        default_factory=list,
        description="Gap attribute names still remaining",
    )
    evidence_intelligence_result: Optional[dict] = Field(
        None,
        description="Serialized EvidenceIntelligenceResult (RAG + Graph)",
    )
    retrieval_result: Optional[dict] = Field(
        None,
        description="Serialized UnifiedRetrievalResult from the feedback query stage",
    )
    stage_timings_ms: Dict[str, float] = Field(
        default_factory=dict,
        description="Timing breakdown by execution stage in milliseconds",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if feedback loop failed",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _validate_max_rounds(max_rounds: int) -> int:
    """Validate and clamp max_rounds to safe bounds."""
    if max_rounds < 0:
        return 0
    return min(max_rounds, MAX_FEEDBACK_ROUNDS)


def _is_actionable(gap: Gap) -> bool:
    """Determine if a gap warrants a targeted discovery round.

    Actionable gaps are those where resolution would meaningfully
    improve intelligence quality.
    """
    if gap.severity == GapSeverity.OPTIONAL:
        return False
    return True


def _filter_actionable_gaps(gaps: List[Gap]) -> List[Gap]:
    """Return only actionable gaps."""
    return [g for g in gaps if _is_actionable(g)]


def _build_intelligence_from_reanalysis(
    reanalysis: TargetedReanalysisResult,
) -> AttributeIntelligenceResult:
    """Merge existing + additional intelligence from reanalysis into one result.

    This is used as the 'combined' intelligence for the next gap detection round.
    """
    existing = reanalysis.existing_intelligence

    if reanalysis.additional_intelligence_result is None:
        return copy.deepcopy(existing)

    additional = reanalysis.additional_intelligence_result

    # Merge: existing normalized_attributes + additional normalized_attributes
    merged_attrs = list(existing.normalized_attributes) + list(additional.normalized_attributes)

    # Merge: existing validation_results + additional validation_results
    merged_validations = list(existing.validation_results) + list(additional.validation_results)

    # Merge: existing conflicts + additional conflicts
    merged_conflicts = list(existing.conflicts) + list(additional.conflicts)

    # Merge: existing resolutions + additional resolutions
    merged_resolutions = list(existing.resolutions) + list(additional.resolutions)

    # Merge: existing enriched + additional enriched
    merged_enriched = list(existing.enriched_attributes) + list(additional.enriched_attributes)

    # Merge: existing attributes (raw) + additional attributes (raw)
    merged_raw = list(existing.attributes) + list(additional.attributes)

    total = len(merged_attrs)
    valid = sum(
        1 for v in merged_validations
        if hasattr(v, "is_valid") and v.is_valid
    )
    invalid = total - valid

    return AttributeIntelligenceResult(
        status=existing.status if additional.status == PipelineStatus.COMPLETED else additional.status,
        attributes=merged_raw,
        normalized_attributes=merged_attrs,
        enriched_attributes=merged_enriched,
        validation_results=merged_validations,
        conflicts=merged_conflicts,
        resolutions=merged_resolutions,
        error=existing.error or additional.error,
        total_attributes=total,
        valid_attributes=valid,
        invalid_attributes=invalid,
        conflict_count=len(merged_conflicts),
        resolved_conflict_count=sum(
            1 for r in merged_resolutions
            if hasattr(r, "status") and r.status.value == "resolved"
        ),
        unresolved_conflict_count=sum(
            1 for r in merged_resolutions
            if hasattr(r, "status") and r.status.value == "unresolved"
        ),
    )


def _extract_intelligence_from_product_result(
    pi_result: ProductIntelligenceResult,
) -> Optional[AttributeIntelligenceResult]:
    """Extract AttributeIntelligenceResult from ProductIntelligenceResult."""
    if pi_result.evidence_result is None:
        return None
    if pi_result.evidence_result.intelligence_result is None:
        return None
    return AttributeIntelligenceResult.model_validate(
        pi_result.evidence_result.intelligence_result
    )


def _detect_gaps(
    intelligence: AttributeIntelligenceResult,
    expected_attributes: List[ExpectedAttribute],
) -> GapDetectionResult:
    """Run gap detection using existing intelligence."""
    return detect_attribute_gaps(
        expected_attributes=expected_attributes,
        attributes=intelligence.normalized_attributes,
        validation_results=intelligence.validation_results,
        conflicts=intelligence.conflicts,
        resolutions=intelligence.resolutions,
    )


def _deserialize_selected_sources(
    selected_candidates: List[Dict[str, Any]],
) -> List[CandidateSource]:
    """Deserialize CandidateSource dicts from TargetedDiscoveryResult."""
    return [CandidateSource(**c) for c in selected_candidates]


def _attempt_key(gap: Gap, query: str) -> str:
    """Create a deterministic key for duplicate round protection."""
    return f"{gap.attribute_name.strip().lower()}|{query.strip().lower()}"


async def _run_retrieval(
    product_context: ProductContext,
    *,
    embedding_service=None,
    vector_store=None,
    neo4j=None,
) -> Optional[dict]:
    """Run the existing unified RAG + Graph retrieval for the product.

    Returns the serialized UnifiedRetrievalResult, or None when the
    retrieval services are unavailable or retrieval fails. This is the
    feedback/query integration point for the existing retrieval layer.
    """
    if not all([embedding_service, vector_store]):
        return None

    try:
        from app.modules.evidence_intelligence.retrieval import UnifiedRetrievalService
        from app.modules.knowledge_graph.retrieval import GraphRetrievalService
        from app.modules.rag.retrieval import RAGRetrievalService

        rag_service = RAGRetrievalService(
            embedding_service=embedding_service,
            vector_store=vector_store,
        )
        graph_service = GraphRetrievalService(neo4j=neo4j) if neo4j else None

        unified = UnifiedRetrievalService(
            rag_service=rag_service,
            graph_service=graph_service,
        )

        query = " ".join(
            part
            for part in [
                product_context.brand,
                product_context.model_number,
                product_context.product_name,
                product_context.category,
            ]
            if part
        ).strip()
        if not query:
            query = product_context.product_name or "product"

        result = await unified.retrieve(query=query, top_k=5)
        return result.model_dump()
    except Exception as exc:
        logger.warning("RAG retrieval failed (non-fatal): %s", exc)
        return None


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

async def run_product_intelligence_feedback(
    product_context: ProductContext,
    *,
    model: Optional[str] = None,
    max_selected: int = 20,
    max_rounds: int = 1,
    expected_attributes: Optional[List[ExpectedAttribute]] = None,
    storage_service=None,
    embedding_service=None,
    vector_store=None,
    neo4j=None,
) -> ProductIntelligenceFeedbackResult:
    """Run bounded Product Intelligence feedback loop.

    Args:
        product_context: Product information.
        model: Optional LLM model override.
        max_selected: Maximum sources per discovery round.
        max_rounds: Maximum targeted follow-up rounds (0-3).
        expected_attributes: Expected attributes for gap detection.
            Defaults to DEFAULT_EXPECTED_ATTRIBUTES if not provided.
        storage_service: Optional StorageService for evidence storage + RAG.
        embedding_service: Optional EmbeddingService for RAG.
        vector_store: Optional VectorStore for RAG.
        neo4j: Optional Neo4jService for knowledge graph.

    Returns:
        ProductIntelligenceFeedbackResult with full history.
    """
    max_rounds = _validate_max_rounds(max_rounds)
    if expected_attributes is None:
        from app.modules.attribute_extraction.taxonomy import (
            get_expected_attributes_for_product,
        )
        expected_attributes = get_expected_attributes_for_product(product_context)

    # Step 1: Initial Product Intelligence
    try:
        initial_pi = await run_product_intelligence(
            product_context,
            model=model,
            max_selected=max_selected,
            storage_service=storage_service,
            embedding_service=embedding_service,
            vector_store=vector_store,
            neo4j=neo4j,
        )
    except Exception as exc:
        return ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            product_context=product_context,
            initial_intelligence=AttributeIntelligenceResult(
                status=PipelineStatus.FAILED,
                attributes=[],
                normalized_attributes=[],
                enriched_attributes=[],
                validation_results=[],
                conflicts=[],
                resolutions=[],
                error=str(exc),
                total_attributes=0,
                valid_attributes=0,
                invalid_attributes=0,
                conflict_count=0,
                resolved_conflict_count=0,
                unresolved_conflict_count=0,
            ),
            final_intelligence=AttributeIntelligenceResult(
                status=PipelineStatus.FAILED,
                attributes=[],
                normalized_attributes=[],
                enriched_attributes=[],
                validation_results=[],
                conflicts=[],
                resolutions=[],
                error=str(exc),
                total_attributes=0,
                valid_attributes=0,
                invalid_attributes=0,
                conflict_count=0,
                resolved_conflict_count=0,
                unresolved_conflict_count=0,
            ),
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
            error=str(exc),
        )

    # Handle initial PI failure
    if initial_pi.status == ProductIntelligenceStatus.FAILED:
        return ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            product_context=product_context,
            initial_intelligence=AttributeIntelligenceResult(
                status=PipelineStatus.FAILED,
                attributes=[],
                normalized_attributes=[],
                enriched_attributes=[],
                validation_results=[],
                conflicts=[],
                resolutions=[],
                error=initial_pi.error,
                total_attributes=0,
                valid_attributes=0,
                invalid_attributes=0,
                conflict_count=0,
                resolved_conflict_count=0,
                unresolved_conflict_count=0,
            ),
            final_intelligence=AttributeIntelligenceResult(
                status=PipelineStatus.FAILED,
                attributes=[],
                normalized_attributes=[],
                enriched_attributes=[],
                validation_results=[],
                conflicts=[],
                resolutions=[],
                error=initial_pi.error,
                total_attributes=0,
                valid_attributes=0,
                invalid_attributes=0,
                conflict_count=0,
                resolved_conflict_count=0,
                unresolved_conflict_count=0,
            ),
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
            error=initial_pi.error,
        )

    # Extract initial intelligence
    initial_intelligence = _extract_intelligence_from_product_result(initial_pi)
    if initial_intelligence is None:
        initial_intelligence = AttributeIntelligenceResult(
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

    import time
    start_feedback_total = time.perf_counter()
    stage_timings = dict(getattr(initial_pi, "stage_timings_ms", {}) or {})

    # Step 2: Initial Gap Detection
    start_gap = time.perf_counter()
    try:
        initial_gaps = _detect_gaps(initial_intelligence, expected_attributes)
        stage_timings["gap_detection_ms"] = round((time.perf_counter() - start_gap) * 1000, 2)
    except Exception as exc:
        stage_timings["gap_detection_ms"] = round((time.perf_counter() - start_gap) * 1000, 2)
        stage_timings["total_ms"] = round((time.perf_counter() - start_feedback_total) * 1000, 2)
        return ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            product_context=product_context,
            initial_intelligence=initial_intelligence,
            final_intelligence=initial_intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
            stage_timings_ms=stage_timings,
            error=f"Gap detection failed: {exc}",
        )

    actionable = _filter_actionable_gaps(initial_gaps.gaps)
    gaps_initial = len(actionable)

    # No gaps → return early
    if not actionable:
        retrieval_result = await _run_retrieval(
            product_context,
            embedding_service=embedding_service,
            vector_store=vector_store,
            neo4j=neo4j,
        )
        stage_timings["total_ms"] = round((time.perf_counter() - start_feedback_total) * 1000, 2)
        return ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=product_context,
            initial_intelligence=initial_intelligence,
            final_intelligence=initial_intelligence,
            rounds=[
                ProductIntelligenceFeedbackRound(
                    round_number=0,
                    intelligence=initial_intelligence,
                    gap_result=initial_gaps,
                    gaps_before=0,
                    gaps_addressed=[],
                    gaps_remaining=[],
                    new_gaps=[],
                    progress_made=False,
                    status="completed",
                )
            ],
            final_gaps=initial_gaps,
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
            evidence_intelligence_result=initial_pi.evidence_intelligence_result,
            retrieval_result=retrieval_result,
            stage_timings_ms=stage_timings,
        )

    # Feedback rounds
    start_fb_rounds = time.perf_counter()
    rounds: List[ProductIntelligenceFeedbackRound] = []
    current_intelligence = copy.deepcopy(initial_intelligence)
    current_gaps = initial_gaps
    all_addressed: List[str] = []
    attempted_keys: set[str] = set()
    previous_remaining: set[str] = set(g.attribute_name for g in actionable)

    for round_num in range(1, max_rounds + 1):
        actionable = _filter_actionable_gaps(current_gaps.gaps)
        gaps_before = len(actionable)

        if not actionable:
            break

        # Deduplicate: skip gaps already attempted with same query pattern
        novel_gaps = [
            g for g in actionable
            if _attempt_key(g, g.attribute_name) not in attempted_keys
        ]

        if not novel_gaps:
            # No novel gaps → no progress possible
            round_result = ProductIntelligenceFeedbackRound(
                round_number=round_num,
                intelligence=current_intelligence,
                gap_result=current_gaps,
                gaps_before=gaps_before,
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in actionable],
                new_gaps=[],
                progress_made=False,
                status="completed",
            )
            rounds.append(round_result)
            break

        # Mark all novel gaps as attempted
        for g in novel_gaps:
            attempted_keys.add(_attempt_key(g, g.attribute_name))

        # Step 3: Targeted Discovery
        try:
            discovery_result = await execute_targeted_discovery(
                product_context,
                novel_gaps,
                max_sources=max_selected,
            )
        except Exception as exc:
            round_result = ProductIntelligenceFeedbackRound(
                round_number=round_num,
                intelligence=current_intelligence,
                gap_result=current_gaps,
                targeted_discovery=None,
                targeted_reanalysis=None,
                gaps_before=gaps_before,
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in actionable],
                new_gaps=[],
                progress_made=False,
                status="failed",
            )
            rounds.append(round_result)
            break

        # No sources found → no progress possible
        if not discovery_result.selected_candidates:
            round_result = ProductIntelligenceFeedbackRound(
                round_number=round_num,
                intelligence=current_intelligence,
                gap_result=current_gaps,
                targeted_discovery=discovery_result,
                gaps_before=gaps_before,
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in actionable],
                new_gaps=[],
                progress_made=False,
                status="completed",
            )
            rounds.append(round_result)
            break

        # Step 4: Targeted Re-analysis
        selected_sources = _deserialize_selected_sources(
            discovery_result.selected_candidates
        )
        try:
            reanalysis_result = await run_targeted_reanalysis(
                selected_sources,
                existing_intelligence=current_intelligence,
                model=model,
            )
        except Exception as exc:
            round_result = ProductIntelligenceFeedbackRound(
                round_number=round_num,
                intelligence=current_intelligence,
                gap_result=current_gaps,
                targeted_discovery=discovery_result,
                targeted_reanalysis=None,
                gaps_before=gaps_before,
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in actionable],
                new_gaps=[],
                progress_made=False,
                status="failed",
            )
            rounds.append(round_result)
            break

        # Build combined intelligence for next gap detection
        combined_intelligence = _build_intelligence_from_reanalysis(reanalysis_result)

        # Step 5: Gap Detection on combined intelligence
        try:
            new_gaps = _detect_gaps(combined_intelligence, expected_attributes)
        except Exception as exc:
            round_result = ProductIntelligenceFeedbackRound(
                round_number=round_num,
                intelligence=combined_intelligence,
                gap_result=current_gaps,
                targeted_discovery=discovery_result,
                targeted_reanalysis=reanalysis_result,
                gaps_before=gaps_before,
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in actionable],
                new_gaps=[],
                progress_made=False,
                status="failed",
            )
            rounds.append(round_result)
            break

        # Calculate progress
        new_actionable = _filter_actionable_gaps(new_gaps.gaps)
        new_remaining = set(g.attribute_name for g in new_actionable)
        addressed = sorted(previous_remaining - new_remaining)
        newly_discovered = sorted(new_remaining - previous_remaining)
        progress_made = len(addressed) > 0

        all_addressed.extend(addressed)

        round_result = ProductIntelligenceFeedbackRound(
            round_number=round_num,
            intelligence=combined_intelligence,
            gap_result=new_gaps,
            targeted_discovery=discovery_result,
            targeted_reanalysis=reanalysis_result,
            gaps_before=gaps_before,
            gaps_addressed=addressed,
            gaps_remaining=sorted(new_remaining),
            new_gaps=newly_discovered,
            progress_made=progress_made,
            status="completed",
        )
        rounds.append(round_result)

        # Update state for next iteration
        current_intelligence = combined_intelligence
        current_gaps = new_gaps
        previous_remaining = new_remaining

        # Stop if no progress
        if not progress_made:
            break

        # Stop if no actionable gaps remain
        if not new_actionable:
            break

    # Final state
    final_gaps = current_gaps
    final_actionable = _filter_actionable_gaps(final_gaps.gaps)
    final_remaining = sorted(g.attribute_name for g in final_actionable)

    # Determine status
    if final_remaining and all_addressed:
        status = ProductIntelligenceFeedbackStatus.PARTIAL
    elif final_remaining:
        status = ProductIntelligenceFeedbackStatus.PARTIAL
    else:
        status = ProductIntelligenceFeedbackStatus.COMPLETED

    retrieval_result = await _run_retrieval(
        product_context,
        embedding_service=embedding_service,
        vector_store=vector_store,
        neo4j=neo4j,
    )

    stage_timings["feedback_ms"] = round((time.perf_counter() - start_fb_rounds) * 1000, 2)
    stage_timings["total_ms"] = round((time.perf_counter() - start_feedback_total) * 1000, 2)

    return ProductIntelligenceFeedbackResult(
        status=status,
        product_context=product_context,
        initial_intelligence=initial_intelligence,
        final_intelligence=current_intelligence,
        rounds=rounds,
        final_gaps=final_gaps,
        total_rounds=len([r for r in rounds if r.round_number > 0]),
        gaps_initial=gaps_initial,
        gaps_final=len(final_remaining),
        gaps_addressed=sorted(set(all_addressed)),
        gaps_remaining=final_remaining,
        evidence_intelligence_result=initial_pi.evidence_intelligence_result,
        retrieval_result=retrieval_result,
        stage_timings_ms=stage_timings,
    )

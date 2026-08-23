"""Deterministic Combined Conflict Resolution.

Applies source-priority resolution first. If source priority produces
a unique winner, returns that result. If source priority has a tie
(multiple highest-priority values disagree), applies confidence-based
resolution among only the highest-priority candidates.

Pure synchronous functions — no external calls, no LLM, no side effects.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.resolution import (
    ResolvedAttribute,
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.source_priority_resolver import (
    SOURCE_PRIORITY_MAP,
    _extract_source_type,
    _get_source_priority,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _usable_confidence(cv: ConflictValue) -> Optional[float]:
    """Return the confidence if usable, else None."""
    c = cv.confidence
    if c is None:
        return None
    if not (0.0 <= c <= 1.0):
        return None
    return c


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_conflict(
    conflict: AttributeConflict,
) -> ResolutionResult:
    """Resolve a conflict using source independence and semantic confidence scoring.

    Resolution strategy:
    1. Group values by their normalized value (or stripped raw value).
    2. For each group, count the number of distinct independent domains that support it.
    3. Calculate an aggregate score taking into account:
       - Domain Consensus (independent source support is a strong multiplier)
       - Average Product Match Confidence
       - Average Attribute Confidence
       - Source Priority weight
    4. The group with the highest score wins.

    Args:
        conflict: The AttributeConflict to resolve.

    Returns:
        ResolutionResult with status RESOLVED or UNRESOLVED.
    """
    if not conflict.values or len(conflict.values) < 2:
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.UNRESOLVED,
            conflict=conflict,
            reason="Insufficient distinct values to resolve",
        )

    # 1. Group by value
    value_groups: Dict[str, List[ConflictValue]] = {}
    for cv in conflict.values:
        key = (cv.normalized_value or cv.value or "").strip().lower()
        if not key:
            continue
        if key not in value_groups:
            value_groups[key] = []
        value_groups[key].append(cv)

    if len(value_groups) <= 1:
        # If they actually all agree when lowercased, just resolve
        winner = conflict.values[0]
        resolved = ResolvedAttribute(
            attribute_name=conflict.attribute_name,
            value=winner.value or "",
            normalized_value=winner.normalized_value,
            unit=None,
            status="resolved",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.CONFIDENCE,
            confidence=winner.confidence,
            evidence_source_url=winner.evidence_source_url,
            supporting_text=winner.supporting_text,
            resolution_reason="Resolved automatically: All values normalize to the same string.",
            competing_values=list(conflict.values),
            metadata=winner.metadata,
        )
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.RESOLVED,
            resolved_attribute=resolved,
            conflict=conflict,
            reason="All values agree when normalized."
        )

    import logging
    logger = logging.getLogger(__name__)
    
    # 2. Compute scores per group
    group_scores = []
    for key, group in value_groups.items():
        distinct_domains = set()
        total_prod_match = 0.0
        total_attr_conf = 0.0
        max_source_priority = 0

        for cv in group:
            domain = cv.metadata.get("domain") or cv.evidence_source_url
            distinct_domains.add(domain)
            
            total_prod_match += getattr(cv, "product_match_confidence", 1.0)
            total_attr_conf += getattr(cv, "attribute_confidence", 1.0)
            
            st = _extract_source_type(cv)
            sp = _get_source_priority(st)
            if sp > max_source_priority:
                max_source_priority = sp
                
        n = len(group)
        avg_prod_match = total_prod_match / n
        avg_attr_conf = total_attr_conf / n
        
        # Scoring function:
        # Base confidence: average product match * average attribute match
        # Domain multiplier: Each distinct domain provides a boost (consensus)
        # Source Priority multiplier: Small boost for having an official source
        base_confidence = avg_prod_match * avg_attr_conf
        domain_multiplier = 1.0 + (0.5 * (len(distinct_domains) - 1))
        priority_multiplier = 1.0 + (max_source_priority * 0.1)
        
        # Semantic ID Penalty: Penalize distributor SKUs over true MPNs
        semantic_multiplier = 1.0
        if conflict.attribute_name in ("model_number", "mpn"):
            val_str = key
            if val_str.startswith("#") or "sku:" in val_str:
                semantic_multiplier = 0.5  # Heavy penalty for #S-20035M
            elif len(val_str) <= 4 and not val_str.isdigit():
                semantic_multiplier = 0.6  # Penalty for short distributor codes like ZSRS
                
        score = base_confidence * domain_multiplier * priority_multiplier * semantic_multiplier
        
        logger.info(
            "Attribute '%s' value group '%s': avg_prod_match=%.2f, avg_attr_conf=%.2f, "
            "domains=%d, priority_mult=%.2f -> Final Score: %.2f",
            conflict.attribute_name, key, avg_prod_match, avg_attr_conf,
            len(distinct_domains), priority_multiplier, score
        )
        
        # Pick the best representative value from the group (highest source priority or confidence)
        best_cv = max(group, key=lambda cv: (_get_source_priority(_extract_source_type(cv)), cv.confidence))
        
        group_scores.append((score, len(distinct_domains), base_confidence, best_cv, key))

    group_scores.sort(key=lambda x: x[0], reverse=True)

    # Check for tie
    if len(group_scores) > 1:
        top_score = group_scores[0][0]
        runner_up_score = group_scores[1][0]
        # If the scores are exactly the same or extremely close, it's a tie
        if abs(top_score - runner_up_score) < 0.01:
            return ResolutionResult(
                attribute_name=conflict.attribute_name,
                status=ResolutionStatus.UNRESOLVED,
                conflict=conflict,
                reason="Unresolved: Top conflicting values have perfectly tied consensus scores.",
            )

    # 3. We have a clear winner
    winner_score, winner_domains, winner_base_conf, winner_cv, winner_key = group_scores[0]
    winning_st = _extract_source_type(winner_cv) or "other"

    resolved = ResolvedAttribute(
        attribute_name=conflict.attribute_name,
        value=winner_cv.value or "",
        normalized_value=winner_cv.normalized_value,
        unit=None,
        status="resolved",
        resolution_status=ResolutionStatus.RESOLVED,
        resolution_method=ResolutionMethod.CONFIDENCE,
        confidence=winner_cv.confidence,
        evidence_source_url=winner_cv.evidence_source_url,
        supporting_text=winner_cv.supporting_text,
        resolution_reason=(
            f"Resolved by Semantic Consensus: Score {winner_score:.2f} "
            f"supported by {winner_domains} independent domain(s)."
        ),
        competing_values=list(conflict.values),
        metadata=winner_cv.metadata,
    )

    logger.info(
        "Resolved conflict for '%s': Winner is '%s' with score %.2f",
        conflict.attribute_name, winner_cv.value, winner_score
    )

    return ResolutionResult(
        attribute_name=conflict.attribute_name,
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
        reason=(f"Semantic consensus resolution: Winner selected based on independent source support.")
    )

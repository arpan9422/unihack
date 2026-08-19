"""Attribute Enrichment batch service.

Wraps the single-attribute enricher to process multiple ExtractedAttributes
against a list of EvidenceItems. Sequential async processing for correctness
and traceability.

This module does NOT:
- Implement complex concurrency
- Implement worker pools or queues
- Implement retries
- Implement LangGraph nodes
- Implement agent loops
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional

from app.modules.attribute_extraction.enricher import enrich_attribute
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractedAttribute,
)
from app.modules.evidence_acquisition.models import EvidenceItem

logger = logging.getLogger(__name__)


def _build_evidence_index(
    evidence_items: List[EvidenceItem],
) -> Dict[str, EvidenceItem]:
    """Build a URL-to-evidence index, keeping the first match for duplicates."""
    index: Dict[str, EvidenceItem] = {}
    for evidence in evidence_items:
        if evidence.source_url not in index:
            index[evidence.source_url] = evidence
    return index


async def enrich_attributes_batch(
    attributes: List[ExtractedAttribute],
    evidence_items: List[EvidenceItem],
    *,
    model: Optional[str] = None,
    use_llm_enrichment: bool = False,
) -> List[EnrichedAttribute]:
    """Enrich multiple attributes using evidence content.

    Matches each attribute to its EvidenceItem by URL, performing fast
    deterministic provenance enrichment by default (0 extra LLM calls),
    or bounded LLM enrichment when explicitly requested.

    Args:
        attributes: List of extracted attributes to enrich.
        evidence_items: List of evidence items available for enrichment.
        model: Optional model override passed to enrich_attribute().
        use_llm_enrichment: If True, uses LLM for enrichment. Default False (fast path).

    Returns:
        List of EnrichedAttribute objects preserving input order.
    """
    if not attributes:
        return []

    evidence_index = _build_evidence_index(evidence_items)
    results: List[EnrichedAttribute] = []

    for attribute in attributes:
        evidence = evidence_index.get(attribute.evidence_source_url)

        if evidence is None:
            results.append(
                EnrichedAttribute(
                    original=attribute,
                    enrichment_status=EnrichmentStatus.NOT_ENRICHED,
                    enrichment_notes="Matching evidence not available",
                )
            )
            continue

        try:
            import inspect
            sig = inspect.signature(enrich_attribute)
            if "use_llm" in sig.parameters:
                enriched = await enrich_attribute(
                    attribute,
                    evidence,
                    model=model,
                    use_llm=use_llm_enrichment,
                )
            else:
                enriched = await enrich_attribute(attribute, evidence, model=model)
            results.append(enriched)
        except Exception as exc:
            logger.warning(
                "Enrichment failed for attribute '%s' from %s: %s",
                attribute.attribute_name,
                attribute.evidence_source_url,
                exc,
            )
            results.append(
                EnrichedAttribute(
                    original=attribute,
                    enrichment_status=EnrichmentStatus.FAILED,
                    enrichment_notes=f"Enrichment failed: {exc}",
                )
            )

    return results
